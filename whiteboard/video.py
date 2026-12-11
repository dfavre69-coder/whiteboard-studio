"""Accès à ffmpeg : durée des fichiers audio et écriture de la vidéo.

La vidéo est produite en deux temps : les images sont encodées en H.264 dans un fichier temporaire,
puis la bande-son est mixée (voix off, musique atténuée sous la voix, normalisation) et
assemblée avec la vidéo sans la réencoder.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .i18n import tr

_CREATION = {"creationflags": 0x08000000} if sys.platform == "win32" else {}  # pas de console noire


def chemin_ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        trouve = shutil.which("ffmpeg")
        if trouve:
            return trouve
        raise RuntimeError(tr("ffmpeg not found: run install.bat again (imageio-ffmpeg package)."))


def duree_audio(chemin: str) -> float:
    """Durée d'un fichier audio en secondes (lue par ffmpeg)."""
    res = subprocess.run([chemin_ffmpeg(), "-hide_banner", "-i", chemin],
                         capture_output=True, text=True, errors="replace", **_CREATION)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr)
    if not m:
        raise ValueError(tr("Cannot read the duration of “{path}”.", path=chemin))
    h, mn, s = m.groups()
    return int(h) * 3600 + int(mn) * 60 + float(s)


@dataclass
class PisteAudio:
    chemin: str
    debut: float  # secondes


def filtre_mixage(n_voix: int, musique: bool, duree: float, volume_musique: float,
                  ducking: bool = True, normaliser: bool = True,
                  voix: list[PisteAudio] | None = None) -> str:
    """Graphe de filtres ffmpeg du mixage. Entrées : 0 = vidéo, 1… = voix, puis musique."""
    voix = voix or []
    filtres, voies = [], []
    i = 1
    for v in voix:
        ms = max(0, int(round(v.debut * 1000)))
        filtres.append(f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay=delays={ms}:all=1[v{i}]")
        i += 1
    if n_voix == 1:
        filtres.append("[v1]acopy[vmix]")
    elif n_voix > 1:
        filtres.append(f"{''.join(f'[v{k}]' for k in range(1, n_voix + 1))}amix=inputs={n_voix}:normalize=0:"
                       f"duration=longest[vmix]")
    if n_voix:
        if musique and ducking:
            filtres.append("[vmix]asplit=2[vmix1][vsc]")
            voies.append("[vmix1]")
        else:
            voies.append("[vmix]")
    if musique:
        fin = max(0.0, duree - 2.0)
        filtres.append(f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={volume_musique:.3f},"
                       f"afade=t=in:d=1,afade=t=out:st={fin:.2f}:d=2[mus0]")
        if n_voix and ducking:
            # La musique baisse dès que la voix parle (compression pilotée par la voix), puis remonte.
            filtres.append("[mus0][vsc]sidechaincompress=threshold=0.02:ratio=6:attack=12:release=350:"
                           "makeup=1:level_sc=1.5[mus]")
        else:
            filtres.append("[mus0]acopy[mus]")
        voies.append("[mus]")
        i += 1
    if len(voies) == 1:
        filtres.append(f"{voies[0]}apad[mix]")
    else:
        filtres.append(f"{''.join(voies)}amix=inputs={len(voies)}:normalize=0:duration=longest,apad[mix]")
    if normaliser:
        # -14 LUFS : le niveau auquel YouTube ramène les vidéos ; -1.5 dBTP évite toute saturation.
        filtres.append("[mix]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
    else:
        filtres.append("[mix]alimiter=limit=0.95[a]")
    return ";".join(filtres)


class EcrivainVideo:
    """Reçoit les images une par une et les encode en MP4 (H.264 + AAC)."""

    def __init__(self, sortie: str, largeur: int, hauteur: int, fps: int, duree: float,
                 voix: list[PisteAudio] | None = None, musique: str = "",
                 volume_musique: float = 0.12, qualite: int = 20, ducking: bool = True,
                 normaliser: bool = True):
        self.sortie, self.fps, self.duree = sortie, fps, duree
        self.voix, self.musique, self.volume_musique = voix or [], musique, volume_musique
        self.ducking, self.normaliser = ducking, normaliser
        self._temp = str(Path(sortie).with_name(Path(sortie).stem + ".video-temp.mp4"))
        cmd = [chemin_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{largeur}x{hauteur}",
               "-r", str(fps), "-i", "-",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", str(qualite),
               "-pix_fmt", "yuv420p", "-an", "-t", f"{duree:.3f}", self._temp]
        self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, **_CREATION)

    def ecrire(self, image) -> None:
        try:
            self._proc.stdin.write(image.tobytes())
        except (BrokenPipeError, OSError):
            self._fin_video()

    def _fin_video(self) -> None:
        if self._proc.stdin and not self._proc.stdin.closed:
            try:
                self._proc.stdin.close()
            except OSError:
                pass
        erreur = self._proc.stderr.read().decode("utf-8", "replace") if self._proc.stderr else ""
        code = self._proc.wait()
        if code != 0:
            raise RuntimeError(tr("ffmpeg failed (code {code}):\n{detail}", code=code, detail=erreur.strip()))

    def fermer(self) -> None:
        self._fin_video()
        voix = [v for v in self.voix if Path(v.chemin).exists()]
        musique = self.musique if self.musique and Path(self.musique).exists() else ""
        try:
            if not voix and not musique:
                shutil.move(self._temp, self.sortie)
                return
            cmd = [chemin_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-i", self._temp]
            for v in voix:
                cmd += ["-i", v.chemin]
            if musique:
                cmd += ["-stream_loop", "-1", "-i", musique]
            graphe = filtre_mixage(len(voix), bool(musique), self.duree, self.volume_musique,
                                   self.ducking, self.normaliser, voix)
            cmd += ["-filter_complex", graphe, "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                    "-t", f"{self.duree:.3f}", self.sortie]
            res = subprocess.run(cmd, capture_output=True, text=True, errors="replace", **_CREATION)
            if res.returncode != 0:
                raise RuntimeError(tr("ffmpeg failed while mixing (code {code}):\n{detail}", code=res.returncode,
                                      detail=res.stderr.strip()))
        finally:
            if os.path.exists(self._temp):
                try:
                    os.remove(self._temp)
                except OSError:
                    pass

    def annuler(self) -> None:
        try:
            self._proc.kill()
        finally:
            self._proc.wait()
            if os.path.exists(self._temp):
                try:
                    os.remove(self._temp)
                except OSError:
                    pass
