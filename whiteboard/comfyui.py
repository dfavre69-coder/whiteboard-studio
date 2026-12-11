"""Illustrations dessinées en local par ComfyUI (Z-Image Turbo, FLUX.2 Klein ou votre workflow).

Aucun abonnement ni clé API : Whiteboard Studio démarre ComfyUI tout seul (s'il ne tourne pas
déjà), lui envoie un workflow par image par son API HTTP, récupère l'image et arrête ComfyUI
ensuite pour rendre la carte graphique à Qwen3-TTS.

Le même module installe ComfyUI (version portable officielle pour cartes NVIDIA) et télécharge
les modèles, images et vidéo, avec reprise des téléchargements interrompus
(`python -m whiteboard comfyui installer`, proposé par install.bat).

Les prompts d'images sont rédigés à partir des scènes : par Claude (abonnement) ou Ollama si on
le souhaite — une seule demande pour toutes les scènes —, sinon directement à partir de l'idée
imposée, du titre et de la voix off.
"""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from PIL import Image

from .config import Reglages, dossier_config
from .forfait import Arrete, Demande, ErreurForfait

URL_PORTABLE = "https://github.com/Comfy-Org/ComfyUI/releases/latest/download/ComfyUI_windows_portable_nvidia.7z"
DELAI_DEMARRAGE = 240        # secondes pour que ComfyUI réponde (premier lancement : plus long)
DELAI_IMAGE = 15 * 60        # secondes par image (le premier chargement des modèles est lent)
JOURNAL = dossier_config() / "comfyui.log"

STYLE_LOCAL_PAR_DEFAUT = (
    "flat vector illustration for a whiteboard explainer video, clean bold black outlines of even thickness, "
    "flat solid colors without gradients or textures, simple readable shapes, one clear subject centered "
    "with generous margins, plain pure white background, no shadows, no frame, no text, no letters, no numbers")


# ---------------------------------------------------------------------------
# Catalogue des modèles
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Fichier:
    dossier: str     # sous-dossier de ComfyUI/models
    nom: str
    url: str
    go: float        # taille approximative, en Go


@dataclass(frozen=True)
class Modele:
    cle: str
    libelle: str
    genre: str                       # « image » ou « video »
    fichiers: tuple[Fichier, ...]
    description: str = ""
    restreint: bool = False          # dépôt Hugging Face à accès accepté (jeton nécessaire)
    page: str = ""

    @property
    def go(self) -> float:
        return sum(f.go for f in self.fichiers)


HF = "https://huggingface.co"
MODELES: dict[str, Modele] = {m.cle: m for m in (
    Modele("z-image-turbo", "Z-Image Turbo", "image", (
        Fichier("diffusion_models", "z_image_turbo_bf16.safetensors",
                f"{HF}/Comfy-Org/z_image_turbo/resolve/main/split_files/diffusion_models/z_image_turbo_bf16.safetensors", 12.3),
        Fichier("text_encoders", "qwen_3_4b.safetensors",
                f"{HF}/Comfy-Org/z_image_turbo/resolve/main/split_files/text_encoders/qwen_3_4b.safetensors", 8.0),
        Fichier("vae", "ae.safetensors",
                f"{HF}/Comfy-Org/z_image_turbo/resolve/main/split_files/vae/ae.safetensors", 0.3),
    ), "Recommandé : très rapide (8 étapes), excellent en aplats nets. 12 Go de mémoire vidéo conseillés."),
    Modele("flux2-klein-4b", "FLUX.2 Klein 4B", "image", (
        Fichier("diffusion_models", "flux-2-klein-4b.safetensors",
                f"{HF}/Comfy-Org/flux2-klein/resolve/main/split_files/diffusion_models/flux-2-klein-4b.safetensors", 7.8),
        Fichier("text_encoders", "qwen_3_4b.safetensors",
                f"{HF}/Comfy-Org/flux2-klein/resolve/main/split_files/text_encoders/qwen_3_4b.safetensors", 8.0),
        Fichier("vae", "flux2-vae.safetensors",
                f"{HF}/Comfy-Org/flux2-dev/resolve/main/split_files/vae/flux2-vae.safetensors", 0.3),
    ), "Autre style de rendu (4 étapes), partage l'encodeur de texte de Z-Image Turbo."),
    Modele("ltx-2.5", "LTX-2.5 (vidéo, pour plus tard)", "video", (
        Fichier("diffusion_models", "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
                f"{HF}/Lightricks/LTX-2.5/resolve/main/diffusion_models/"
                "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors", 21.5),
        Fichier("text_encoders", "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
                f"{HF}/Lightricks/LTX-2.5/resolve/main/text_encoders/"
                "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors", 15.4),
        Fichier("vae", "ltx-2.5-video-vae-bf16.safetensors",
                f"{HF}/Lightricks/LTX-2.5/resolve/main/vae/ltx-2.5-video-vae-bf16.safetensors", 1.5),
        Fichier("vae", "ltx-2.5-audio-vae-bf16.safetensors",
                f"{HF}/Lightricks/LTX-2.5/resolve/main/vae/ltx-2.5-audio-vae-bf16.safetensors", 0.4),
        Fichier("latent_upscale_models", "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
                f"{HF}/Lightricks/LTX-2.5/resolve/main/latent_upscale_models/"
                "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors", 1.0),
    ), "Vidéo avec son (texte → vidéo, image → vidéo). Version INT8 allégée, 24 Go de mémoire vidéo conseillés.",
        restreint=True, page=f"{HF}/Lightricks/LTX-2.5"),
)}
MODELES_IMAGES = [c for c, m in MODELES.items() if m.genre == "image"]
LIBELLES_MOTEURS = {"chatgpt": "ChatGPT (abonnement, via Codex)", "comfyui": "ComfyUI (local, sur la carte graphique)"}
LIBELLES_REDACTEURS = {"claude": "Claude (abonnement)", "ollama": "Ollama (local)",
                       "aucun": "Aucun : idée imposée, titre et voix off"}


# ---------------------------------------------------------------------------
# Trouver ComfyUI
# ---------------------------------------------------------------------------
@dataclass
class Installation:
    racine: Path          # dossier qui contient ComfyUI/main.py (portable) ou main.py
    comfy: Path           # dossier de main.py
    python: Path | None   # python qui lance ComfyUI
    portable: bool

    @property
    def modeles(self) -> Path:
        return self.comfy / "models"


NOMS_ENVS = (".venv", "venv", "env", ".env", "venv_comfyui", "comfyui_env", "comfy_env", "python_env")


def _exe(dossier: Path) -> list[Path]:
    """python.exe d'un dossier d'environnement (venv) ou d'un Python embarqué."""
    if sys.platform == "win32":
        return [dossier / "Scripts" / "python.exe", dossier / "python.exe"]
    return [dossier / "bin" / "python", dossier / "bin" / "python3", dossier / "python"]


def _pythons_des_lanceurs(dossiers: list[Path]) -> list[Path]:
    """Le Python que lancent les scripts de démarrage (run_nvidia_gpu.bat, lancer_comfyui.bat…)."""
    trouves: list[Path] = []
    for d in dossiers:
        try:
            scripts = [f for f in d.iterdir() if f.suffix.lower() in (".bat", ".cmd", ".ps1", ".sh")][:40]
        except OSError:
            continue
        for f in scripts:
            try:
                texte = f.read_text(encoding="utf-8", errors="replace")[:20000]
            except OSError:
                continue
            if "main.py" not in texte and "comfy" not in texte.lower():
                continue
            texte = re.sub(r"%~dp0\\?|\$PSScriptRoot[\\/]?", lambda m: str(f.parent) + "\\", texte, flags=re.I)
            texte = os.path.expandvars(texte)  # %USERPROFILE%, %LOCALAPPDATA%…
            for m in re.finditer(r'"([^"\r\n]*?python[w3]?(?:\.exe)?)"|(\S*?python[w3]?\.exe)', texte, flags=re.I):
                brut = (m.group(1) or m.group(2)).replace("\\", "/")
                chemin = Path(brut) if Path(brut).is_absolute() else f.parent / brut
                trouves.append(chemin)
            # « call venv\Scripts\activate » puis « python main.py »
            for m in re.finditer(r"([^\s\"']*?)[\\/](?:Scripts|bin)[\\/]activate", texte, flags=re.I):
                base = m.group(1).replace("\\", "/")
                env = Path(base) if Path(base).is_absolute() else f.parent / base
                trouves += _exe(env)
    return trouves


def candidats_python(comfy: Path, impose: str = "") -> list[Path]:
    """Tous les Python plausibles pour ce ComfyUI, du plus sûr au moins sûr (sans doublons)."""
    win = sys.platform == "win32"
    parent = comfy.parent
    bases = [comfy, parent, parent.parent]
    candidats: list[Path] = []
    if impose.strip():
        candidats.append(Path(impose.strip().strip('"')))
    candidats.append(parent / "python_embeded" / ("python.exe" if win else "python"))
    candidats += _pythons_des_lanceurs([comfy, parent])
    for base in bases:
        for nom in NOMS_ENVS + ("python", "python_embeded", "python312", "python311", "python313"):
            candidats += _exe(base / nom)
    # Tout dossier d'environnement voisin de ComfyUI (pyvenv.cfg = c'est un venv)
    for base in (comfy, parent):
        try:
            for d in base.iterdir():
                if d.is_dir() and (d / "pyvenv.cfg").is_file():
                    candidats += _exe(d)
        except OSError:
            continue
    # En dernier recours : les environnements des dossiers voisins (une appli qui a installé ComfyUI
    # dans son propre environnement, comme Film Studio) ; ils devront contenir ComfyUI (voir lointains)
    for d in _voisins(parent):
        candidats += _exe(d)
    vus, uniques = set(), []
    for c in candidats:
        try:
            cle = str(c.resolve()).lower()
        except OSError:
            continue
        if cle not in vus and c.is_file():
            vus.add(cle)
            uniques.append(c)
    return uniques


def _voisins(parent: Path) -> list[Path]:
    """Environnements Python (venv) des dossiers voisins de celui de ComfyUI, un niveau plus bas."""
    trouves = []
    try:
        for appli in list(parent.parent.iterdir())[:60]:
            if not appli.is_dir() or appli == parent:
                continue
            for nom in NOMS_ENVS:
                if (appli / nom / "pyvenv.cfg").is_file():
                    trouves.append(appli / nom)
    except OSError:
        pass
    return trouves


def _python_de(comfy: Path, racine: Path, impose: str = "") -> Path | None:
    trouves = candidats_python(comfy, impose)
    return trouves[0] if trouves else None


_VALIDES: dict[str, bool] = {}


def python_valide(python: Path, strict: bool = False) -> bool:
    """Ce Python a-t-il de quoi faire tourner ComfyUI ? Résultat gardé en mémoire.

    `strict` (environnements d'autres applis) : il doit aussi avoir l'interface de ComfyUI installée,
    pour ne pas prendre par erreur l'environnement de Qwen3-TTS, qui a lui aussi torch."""
    modules = "torch, aiohttp, yaml, safetensors" + (", comfyui_frontend_package" if strict else "")
    cle = f"{str(python).lower()}|{strict}"
    if cle not in _VALIDES:
        try:
            r = subprocess.run([str(python), "-c", f"import {modules}"], capture_output=True, timeout=180,
                               creationflags=0x08000000 if sys.platform == "win32" else 0)
            _VALIDES[cle] = r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            _VALIDES[cle] = False
    return _VALIDES[cle]


def choisir_python(inst: "Installation", impose: str = "") -> Path | None:
    """Le premier candidat qui sait vraiment lancer ComfyUI ; un Python imposé est pris tel quel."""
    if impose.strip() and Path(impose.strip().strip('"')).is_file():
        return Path(impose.strip().strip('"'))
    lointains = {str(e).lower() for d in _voisins(inst.comfy.parent) for e in _exe(d)}
    for c in candidats_python(inst.comfy):
        if python_valide(c, strict=str(c).lower() in lointains):
            return c
    return None


def installation(dossier: str | Path | None) -> Installation | None:
    """Reconnaît un ComfyUI : dossier portable, dossier « ComfyUI » ou dossier parent qui en contient un."""
    if not dossier:
        return None
    d = Path(str(dossier).strip().strip('"')).expanduser()
    for comfy in (d / "ComfyUI", d, d / "ComfyUI_windows_portable" / "ComfyUI"):
        if (comfy / "main.py").is_file() and (comfy / "comfy").is_dir():
            racine = comfy.parent if (comfy.parent / "python_embeded").is_dir() else comfy
            py = _python_de(comfy, comfy.parent if racine != comfy else comfy)
            return Installation(racine, comfy, py, (racine / "python_embeded").is_dir())
    return None


def dossier_par_defaut() -> Path:
    return Path.home() / "ComfyUI_windows_portable"


def detecter(reglages: Reglages | None = None) -> list[Installation]:
    """Installations de ComfyUI connues ou présentes aux endroits habituels (Film Studio compris)."""
    vus: list[Installation] = []
    candidats: list[Path] = []
    if reglages is not None and reglages.comfyui_dossier:
        candidats.append(Path(reglages.comfyui_dossier))
    maison = Path.home()
    appli = Path(__file__).resolve().parent.parent
    candidats += [dossier_par_defaut(), maison / "ComfyUI", maison / "Documents" / "ComfyUI", maison / "Desktop",
                  maison / "Bureau", appli.parent]
    if sys.platform == "win32":
        for lettre in "CDEFG":
            candidats += [Path(f"{lettre}:/ComfyUI_windows_portable"), Path(f"{lettre}:/ComfyUI"),
                          Path(f"{lettre}:/IA"), Path(f"{lettre}:/AI")]
    # Un niveau plus bas : <dossier>/<appli>/ComfyUI… (Film Studio installe le sien à côté de lui)
    for base in list(candidats):
        try:
            if base.is_dir():
                candidats += [p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")][:80]
        except OSError:
            continue
    for c in candidats:
        try:
            inst = installation(c)
        except OSError:
            continue
        if inst and all(inst.comfy.resolve() != v.comfy.resolve() for v in vus):
            vus.append(inst)
    return vus


def modeles_presents(inst: Installation, cle: str) -> list[Fichier]:
    """Fichiers manquants du modèle `cle` (liste vide : tout est là)."""
    return [f for f in MODELES[cle].fichiers if not _fichier_present(inst, f)]


def _fichier_present(inst: Installation, f: Fichier) -> bool:
    dossier = inst.modeles / f.dossier
    if (dossier / f.nom).is_file():
        return True
    # Anciens noms de dossiers (unet, clip) et sous-dossiers rangés à la main
    for autre in {"diffusion_models": ("unet",), "text_encoders": ("clip",)}.get(f.dossier, ()):
        if (inst.modeles / autre / f.nom).is_file():
            return True
    return dossier.is_dir() and any(p.name == f.nom for p in dossier.rglob(f.nom))


# ---------------------------------------------------------------------------
# Le serveur ComfyUI
# ---------------------------------------------------------------------------
class Serveur:
    """Client de l'API de ComfyUI ; démarre ComfyUI si besoin et l'arrête s'il l'a démarré."""

    def __init__(self, reglages: Reglages):
        self.reglages = reglages
        self.url = (reglages.comfyui_url or "http://127.0.0.1:8188").rstrip("/")
        self.proc: subprocess.Popen | None = None
        self._journal = None

    # --- HTTP ---------------------------------------------------------------
    def _requete(self, chemin: str, corps: dict | None = None, delai: float = 30) -> bytes:
        donnees = json.dumps(corps).encode("utf-8") if corps is not None else None
        req = urllib.request.Request(self.url + chemin, data=donnees, method="POST" if donnees else "GET",
                                     headers={"Content-Type": "application/json"} if donnees else {})
        with urllib.request.urlopen(req, timeout=delai) as r:
            return r.read()

    def json(self, chemin: str, corps: dict | None = None, delai: float = 30):
        return json.loads(self._requete(chemin, corps, delai).decode("utf-8") or "null")

    def repond(self) -> bool:
        try:
            self.json("/system_stats", delai=3)
            return True
        except (OSError, ValueError):
            return False

    # --- démarrage / arrêt ---------------------------------------------------
    def demarrer(self, etat: Callable[[str], None] | None = None, arret: threading.Event | None = None) -> None:
        if self.repond():
            return
        inst = installation(self.reglages.comfyui_dossier)
        if inst is None:
            raise ErreurForfait(
                "ComfyUI est introuvable. Relancez install.bat (il propose de l'installer avec ses modèles), ou "
                "indiquez son dossier dans Réglages IA et voix › ComfyUI.", bloquante=True)
        if etat:
            etat("Recherche du Python de ComfyUI…")
        python = choisir_python(inst, self.reglages.comfyui_python)
        if python is None:
            essayes = candidats_python(inst.comfy)
            raise ErreurForfait(
                f"Impossible de trouver le Python qui fait tourner ComfyUI ({inst.comfy})."
                + (" Essayés sans succès (torch ou aiohttp absent) : " + ", ".join(str(p) for p in essayes[:5])
                   if essayes else " Aucun python_embeded, venv ou script de lancement trouvé à côté de lui.")
                + "\n\nIndiquez son python.exe dans Réglages IA et voix › ComfyUI › « Python de ComfyUI » "
                  "(celui qu'utilise votre raccourci ou votre .bat de lancement).", bloquante=True)
        port = urllib.parse.urlparse(self.url).port or 8188
        hote = urllib.parse.urlparse(self.url).hostname or "127.0.0.1"
        cmd = [str(python), "-s", str(inst.comfy / "main.py"), "--listen", hote, "--port", str(port),
               "--disable-auto-launch"]
        if inst.portable:
            cmd.append("--windows-standalone-build")
        cmd += _options(self.reglages.comfyui_options)
        JOURNAL.parent.mkdir(parents=True, exist_ok=True)
        self._journal = open(JOURNAL, "w", encoding="utf-8", errors="replace")
        drapeaux = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW : pas de console noire
        self.proc = subprocess.Popen(cmd, cwd=str(inst.racine if inst.portable else inst.comfy), stdout=self._journal, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL, creationflags=drapeaux)
        debut = time.monotonic()
        while not self.repond():
            ecoule = time.monotonic() - debut
            if self.proc.poll() is not None:
                self._fermer_journal()
                raise ErreurForfait("ComfyUI s'est arrêté au démarrage :\n\n" + fin_journal(), bloquante=True)
            if arret is not None and arret.is_set():
                self.arreter()
                raise Arrete()
            if ecoule > DELAI_DEMARRAGE:
                self.arreter()
                raise ErreurForfait("ComfyUI ne répond pas au bout de 4 minutes.\n\n" + fin_journal(),
                                    bloquante=True)
            if etat:
                etat(f"Démarrage de ComfyUI… {int(ecoule)} s")
            time.sleep(1)

    def liberer(self) -> None:
        try:
            self._requete("/free", {"unload_models": True, "free_memory": True}, delai=10)
        except (OSError, ValueError):
            pass

    def arreter(self) -> None:
        """Arrête ComfyUI s'il a été démarré ici ; sinon décharge seulement ses modèles."""
        if self.proc is None:
            self.liberer()
            return
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None
        self._fermer_journal()

    def _fermer_journal(self) -> None:
        if self._journal:
            self._journal.close()
            self._journal = None

    # --- génération -----------------------------------------------------------
    def fichiers_modeles(self, dossier: str) -> list[str] | None:
        try:
            return list(self.json(f"/models/{dossier}", delai=10) or [])
        except (OSError, ValueError):
            return None  # ancienne version de ComfyUI : on ne vérifie pas

    def executer(self, workflow: dict, attente: Callable[[float], None] | None = None,
                 arret: threading.Event | None = None, delai: float = DELAI_IMAGE) -> list[dict]:
        """Envoie un workflow (format API) ; renvoie les images produites (filename, subfolder, type)."""
        try:
            rep = self.json("/prompt", {"prompt": workflow, "client_id": uuid.uuid4().hex})
        except urllib.error.HTTPError as e:
            raise ErreurForfait(_erreur_workflow(e.read().decode("utf-8", "replace")), bloquante=True) from e
        except OSError as e:
            raise ErreurForfait(f"ComfyUI ne répond plus ({e}).", bloquante=True) from e
        ident = rep.get("prompt_id")
        if not ident:
            raise ErreurForfait(_erreur_workflow(json.dumps(rep)), bloquante=True)
        debut = time.monotonic()
        while True:
            ecoule = time.monotonic() - debut
            if arret is not None and arret.is_set():
                try:
                    self._requete("/interrupt", {})
                    self._requete("/queue", {"delete": [ident]})
                except (OSError, ValueError):
                    pass
                raise Arrete()
            if ecoule > delai:
                raise ErreurForfait(f"Pas d'image au bout de {int(delai // 60)} minutes : abandon.")
            try:
                histo = self.json(f"/history/{ident}", delai=10).get(ident)
            except (OSError, ValueError, AttributeError):
                histo = None
            if histo:
                statut = histo.get("status") or {}
                if statut.get("status_str") == "error":
                    raise ErreurForfait("ComfyUI a échoué :\n\n" + _message_execution(statut))
                images = [img for sortie in (histo.get("outputs") or {}).values()
                          for img in sortie.get("images", []) if img.get("type", "output") == "output"]
                if images or statut.get("completed"):
                    if not images:
                        raise ErreurForfait("Le workflow s'est terminé sans enregistrer d'image (nœud SaveImage ?).")
                    return images
            if attente:
                attente(ecoule)
            time.sleep(0.8)

    def telecharger_image(self, img: dict) -> bytes:
        q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img.get("subfolder", ""),
                                    "type": img.get("type", "output")})
        return self._requete(f"/view?{q}", delai=60)


def _options(texte: str) -> list[str]:
    import shlex
    return shlex.split(texte or "", posix=sys.platform != "win32")


def fin_journal(lignes: int = 15) -> str:
    try:
        contenu = JOURNAL.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "(journal introuvable)"
    morceaux = [l for l in contenu.splitlines() if l.strip()]
    return "\n".join(morceaux[-lignes:]) + f"\n\n(journal complet : {JOURNAL})"


def _erreur_workflow(texte: str) -> str:
    try:
        d = json.loads(texte)
    except ValueError:
        return "ComfyUI refuse le workflow :\n\n" + texte[-1500:]
    messages = []
    err = d.get("error") or {}
    if isinstance(err, dict) and err.get("message"):
        messages.append(err["message"] + (f" ({err['details']})" if err.get("details") else ""))
    for noeud, info in (d.get("node_errors") or {}).items():
        for e in info.get("errors", []):
            messages.append(f"nœud {noeud} ({info.get('class_type', '?')}) : {e.get('message', '')} "
                            f"{e.get('details', '')}".strip())
    texte = "\n".join(messages) or texte[-1500:]
    conseil = ""
    bas = texte.lower()
    if "not in" in bas and ("unet_name" in bas or "clip_name" in bas or "vae_name" in bas):
        conseil = ("\n\nUn fichier de modèle manque : relancez install.bat, ou tapez "
                   "« python -m whiteboard comfyui installer » pour le télécharger.")
    elif "invalid prompt" in bas or "does not exist" in bas or "node" in bas and "not found" in bas:
        conseil = "\n\nVotre ComfyUI est peut-être trop ancien pour ce modèle : mettez-le à jour (update_comfyui.bat)."
    return "ComfyUI refuse le workflow :\n\n" + texte + conseil


def _message_execution(statut: dict) -> str:
    for nom, info in statut.get("messages") or []:
        if nom == "execution_error" and isinstance(info, dict):
            msg = f"{info.get('node_type', '')} : {info.get('exception_message', '')}".strip(" :")
            if "out of memory" in msg.lower() or "outofmemory" in msg.lower():
                msg += ("\n\nMémoire vidéo insuffisante : fermez les autres logiciels qui l'utilisent (Ollama, "
                        "Qwen3-TTS), réduisez la taille des images, ou ajoutez « --lowvram » aux options de ComfyUI.")
            return msg
    return json.dumps(statut, ensure_ascii=False)[:1500]


# ---------------------------------------------------------------------------
# Workflows (format API)
# ---------------------------------------------------------------------------
def workflow_z_image(prompt: str, graine: int, largeur: int = 1024, hauteur: int = 1024, etapes: int = 8) -> dict:
    return {
        "28": {"class_type": "UNETLoader", "inputs": {"unet_name": "z_image_turbo_bf16.safetensors",
                                                      "weight_dtype": "default"}},
        "30": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b.safetensors", "type": "lumina2",
                                                      "device": "default"}},
        "29": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "11": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["28", 0], "shift": 3}},
        "27": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["30", 0], "text": prompt}},
        "33": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["27", 0]}},
        "13": {"class_type": "EmptySD3LatentImage", "inputs": {"width": largeur, "height": hauteur, "batch_size": 1}},
        "3": {"class_type": "KSampler", "inputs": {
            "model": ["11", 0], "positive": ["27", 0], "negative": ["33", 0], "latent_image": ["13", 0],
            "seed": graine, "steps": etapes or 8, "cfg": 1, "sampler_name": "res_multistep", "scheduler": "simple",
            "denoise": 1}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["29", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "whiteboard/illus"}},
    }


def workflow_flux2_klein(prompt: str, graine: int, largeur: int = 1024, hauteur: int = 1024,
                         etapes: int = 4) -> dict:
    return {
        "70": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-4b.safetensors",
                                                      "weight_dtype": "default"}},
        "71": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b.safetensors", "type": "flux2",
                                                      "device": "default"}},
        "72": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "74": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["71", 0], "text": prompt}},
        "76": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["74", 0]}},
        "63": {"class_type": "CFGGuider", "inputs": {"model": ["70", 0], "positive": ["74", 0],
                                                     "negative": ["76", 0], "cfg": 1}},
        "61": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "62": {"class_type": "Flux2Scheduler", "inputs": {"steps": etapes or 4, "width": largeur, "height": hauteur}},
        "73": {"class_type": "RandomNoise", "inputs": {"noise_seed": graine}},
        "66": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": largeur, "height": hauteur,
                                                                 "batch_size": 1}},
        "64": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["73", 0], "guider": ["63", 0], "sampler": ["61", 0], "sigmas": ["62", 0],
            "latent_image": ["66", 0]}},
        "65": {"class_type": "VAEDecode", "inputs": {"samples": ["64", 0], "vae": ["72", 0]}},
        "78": {"class_type": "SaveImage", "inputs": {"images": ["65", 0], "filename_prefix": "whiteboard/illus"}},
    }


ESPACES_REMPLACES = {"{PROMPT}", "{LARGEUR}", "{HAUTEUR}", "{GRAINE}"}


def workflow_perso(chemin: str | Path, prompt: str, graine: int, largeur: int, hauteur: int) -> dict:
    """Votre workflow, exporté de ComfyUI au format API (« Export (API) »).

    Repères facultatifs dans les champs : {PROMPT}, {LARGEUR}, {HAUTEUR}, {GRAINE}. Sans {PROMPT},
    le texte du premier nœud CLIPTextEncode reçoit le prompt ; les graines (seed, noise_seed) sont tirées au sort.
    """
    try:
        wf = json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ErreurForfait(f"Workflow illisible ({chemin}) : {e}", bloquante=True) from e
    if not isinstance(wf, dict) or "nodes" in wf or not all(isinstance(v, dict) and "class_type" in v
                                                            for v in wf.values()):
        raise ErreurForfait("Ce workflow n'est pas au format API. Dans ComfyUI : menu Workflow › Export (API).",
                            bloquante=True)
    valeurs = {"{PROMPT}": prompt, "{LARGEUR}": largeur, "{HAUTEUR}": hauteur, "{GRAINE}": graine}
    repere = False
    for noeud in wf.values():
        for nom, val in list(noeud.get("inputs", {}).items()):
            if isinstance(val, str) and val.strip() in valeurs:
                noeud["inputs"][nom] = valeurs[val.strip()]
                repere = repere or val.strip() == "{PROMPT}"
            elif isinstance(val, str) and "{PROMPT}" in val:
                noeud["inputs"][nom] = val.replace("{PROMPT}", prompt)
                repere = True
            elif nom in ("seed", "noise_seed") and isinstance(val, int):
                noeud["inputs"][nom] = graine
    if not repere:
        encodeurs = [n for n in wf.values() if n["class_type"].startswith("CLIPTextEncode")
                     and isinstance(n.get("inputs", {}).get("text"), str)]
        if not encodeurs:
            raise ErreurForfait("Workflow : placez « {PROMPT} » dans le champ de texte du prompt.", bloquante=True)
        encodeurs[0]["inputs"]["text"] = prompt
    return wf


def construire_workflow(reglages: Reglages, prompt: str, graine: int) -> dict:
    l, h = int(reglages.comfyui_largeur or 1024), int(reglages.comfyui_hauteur or 1024)
    etapes = int(reglages.comfyui_etapes or 0)
    if reglages.comfyui_modele == "perso":
        if not reglages.comfyui_workflow:
            raise ErreurForfait("Aucun workflow personnalisé choisi (Réglages IA et voix › ComfyUI).", bloquante=True)
        return workflow_perso(reglages.comfyui_workflow, prompt, graine, l, h)
    if reglages.comfyui_modele == "flux2-klein-4b":
        return workflow_flux2_klein(prompt, graine, l, h, etapes or 4)
    return workflow_z_image(prompt, graine, l, h, etapes or 8)


# ---------------------------------------------------------------------------
# Prompts d'images
# ---------------------------------------------------------------------------
CONSIGNE_REDACTION = """Tu prépares les prompts d'un générateur d'images (modèle de diffusion) pour une vidéo explicative YouTube au style « tableau blanc » : chaque image sera redessinée trait par trait par une main, puis colorée, pendant que la voix off parle.

Sujet de la vidéo : {SUJET}

Pour chaque scène ci-dessous, écris en anglais UNE description visuelle concrète (40 à 70 mots) de l'image qui illustre le mieux l'idée principale dite par la voix off : le sujet, les éléments visibles, leur disposition. Peu d'éléments, bien séparés, lisibles en petit. Reste fidèle aux faits (époque, lieu, matériel). Aucun texte, lettre ou chiffre dans l'image, pas de personnage, logo ni œuvre protégés. Quand une « idée imposée » est donnée, suis-la. Garde la même apparence à une personne ou un objet qui revient d'une scène à l'autre. N'écris PAS le style graphique : il est ajouté à part.

{SCENES}

Réponds uniquement par un objet JSON, sans commentaire, dont les clés sont les noms des images, par exemple :
{{"{EXEMPLE}": "A ..."}}"""


def _contexte_scene(scene, demande_cle: str, idee: str) -> str:
    texte = " / ".join(l.strip() for l in re.sub(r"\[[^\]]*\]", "", scene.texte).split("\n") if l.strip())
    lignes = [f"### {demande_cle}"]
    if scene.titre.strip():
        lignes.append(f"Titre : {scene.titre.strip()}")
    if texte:
        lignes.append(f"Texte écrit à l'écran : {texte}")
    if scene.narration.strip():
        lignes.append(f"Voix off : {scene.narration.strip()}")
    lignes.append(f"Idée imposée : {idee}" if idee else "Idée imposée : aucune")
    return "\n".join(lignes)


def consigne_redaction(projet, demandes, sujet: str = "") -> str:
    from .illustrations import sujet_par_defaut
    blocs = "\n\n".join(_contexte_scene(projet.scenes[d.index], d.cle, d.description) for d in demandes)
    return (CONSIGNE_REDACTION.replace("{SUJET}", sujet.strip() or sujet_par_defaut(projet) or "(non précisé)")
            .replace("{SCENES}", blocs).replace("{EXEMPLE}", demandes[0].cle if demandes else "illus_01"))


def lire_descriptions(reponse: str) -> dict[str, str]:
    """Le JSON {clé: description} de la réponse de l'IA (tolère du texte autour)."""
    texte = re.sub(r"```(?:json)?", "", reponse or "")
    debut, fin = texte.find("{"), texte.rfind("}")
    if debut < 0 or fin <= debut:
        return {}
    try:
        d = json.loads(texte[debut:fin + 1])
    except ValueError:
        return {}
    if isinstance(d, dict) and isinstance(d.get("images"), (dict, list)):
        d = d["images"]
    if isinstance(d, list):  # [{"cle": …, "description": …}]
        d = {str(x.get("cle") or x.get("fichier") or x.get("nom") or ""): x.get("description") or x.get("prompt")
             for x in d if isinstance(x, dict)}
    return {Path(str(k)).stem.lower(): str(v).strip() for k, v in d.items() if isinstance(v, str) and v.strip()}


def description_simple(scene, idee: str) -> str:
    """Sans rédacteur : l'idée imposée, sinon ce que dit la scène (le Qwen3 du modèle comprend le français)."""
    if idee.strip():
        return idee.strip()
    morceaux = [scene.titre.strip(), re.sub(r"\[[^\]]*\]", "", scene.texte).replace("\n", ", ").strip(),
                scene.narration.strip()]
    texte = ". ".join(m for m in morceaux if m)
    return "Illustration de l'idée suivante : " + (texte[:500] or "une idée simple")


def prompt_final(description: str, style: str = "") -> str:
    style = (style or "").strip().rstrip(".") or STYLE_LOCAL_PAR_DEFAUT
    return f"{description.strip().rstrip('.')}. Style: {style}."


@dataclass
class PlanPrompts:
    """Tout ce qu'il faut pour écrire les prompts, préparé à partir du projet (dans le fil de l'interface)."""
    consigne: str                                  # demande faite au rédacteur (Claude, Ollama)
    images: list[tuple[str, str, str]]             # (clé, libellé, description tirée de la scène)
    style: str = ""


def plan_prompts(projet, demandes, style: str = "", sujet: str = "") -> PlanPrompts:
    """`demandes` : celles d'illustrations.preparer()."""
    return PlanPrompts(consigne_redaction(projet, demandes, sujet) if demandes else "",
                       [(d.cle, f"scène {d.index + 1}", description_simple(projet.scenes[d.index], d.description))
                        for d in demandes], style)


def rediger(plan: PlanPrompts, reglages: Reglages, etat: Callable[[str], None] | None = None,
            arret: threading.Event | None = None) -> tuple[list[Demande], list[str]]:
    """Les prompts finals : descriptions de Claude ou d'Ollama (une seule demande), sinon tirées des scènes."""
    remarques: list[str] = []
    redacteur = reglages.comfyui_redacteur or "aucun"
    descriptions: dict[str, str] = {}
    if redacteur in ("claude", "ollama") and plan.images:
        try:
            if redacteur == "claude":
                from .forfait import generer_claude
                reponse = generer_claude(plan.consigne, reglages,
                                         lambda s: etat and etat(f"Claude écrit les prompts d'images… {int(s)} s"),
                                         arret, delai=10 * 60)
            else:
                from .ollama import generer
                reponse = generer(plan.consigne, reglages,
                                  lambda t, st: etat and etat("Ollama écrit les prompts d'images… "
                                                              f"{st.caracteres} caractères"), arret)
            descriptions = lire_descriptions(reponse)
            if not descriptions:
                remarques.append(f"Réponse de {LIBELLES_REDACTEURS[redacteur]} illisible : descriptions tirées "
                                 "des scènes.")
        except Exception as e:  # noqa: BLE001 — on dessine quand même, avec les descriptions simples
            if type(e).__name__ == "Arrete":
                raise Arrete() from e
            remarques.append(f"Prompts d'images non rédigés par {LIBELLES_REDACTEURS[redacteur]} ({e}) : "
                             "descriptions tirées des scènes.")
        manquantes = [cle for cle, _, _ in plan.images if cle not in descriptions]
        if descriptions and manquantes:
            remarques.append("Sans description rédigée : " + ", ".join(manquantes) + " (tirée de la scène).")
    style = plan.style or reglages.comfyui_style
    return [Demande(cle, libelle, prompt_final(descriptions.get(cle) or simple, style))
            for cle, libelle, simple in plan.images], remarques


# ---------------------------------------------------------------------------
# Génération des illustrations
# ---------------------------------------------------------------------------
def verifier_modele(serveur: Serveur, reglages: Reglages) -> None:
    if reglages.comfyui_modele == "perso":
        return
    modele = MODELES.get(reglages.comfyui_modele or "z-image-turbo") or MODELES["z-image-turbo"]
    manquants = []
    for f in modele.fichiers:
        presents = serveur.fichiers_modeles(f.dossier)
        if presents is None:
            return
        if not any(Path(p.replace("\\", "/")).name == f.nom for p in presents):
            manquants.append(f"{f.dossier}/{f.nom}")
    if manquants:
        raise ErreurForfait(f"Modèle {modele.libelle} incomplet dans ComfyUI, il manque : " + ", ".join(manquants)
                            + ".\n\nTapez « python -m whiteboard comfyui installer » (ou relancez install.bat) "
                              "pour le télécharger.", bloquante=True)


def generer_illustrations(plan: PlanPrompts | list[Demande], dossier: str | Path, reglages: Reglages,
                          etat: Callable[[str], None] | None = None,
                          arret: threading.Event | None = None) -> tuple[list[Path], list[str]]:
    """Dessine les illustrations une à une avec ComfyUI. Renvoie (images obtenues, problèmes rencontrés).

    `plan` : celui de plan_prompts() (les prompts sont alors rédigés d'abord, avant de démarrer ComfyUI
    pour laisser la mémoire vidéo à Ollama), ou directement des demandes aux prompts finals.
    Comme pour ChatGPT, une erreur sur une image n'arrête pas les suivantes, sauf si elle est bloquante.
    """
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    images: list[Path] = []
    problemes: list[str] = []
    serveur = Serveur(reglages)
    try:
        if isinstance(plan, PlanPrompts):
            demandes, remarques = rediger(plan, reglages, etat, arret)
            problemes += remarques
        else:
            demandes = list(plan)
        serveur.demarrer(etat, arret)
        verifier_modele(serveur, reglages)
        n = len(demandes)
        for k, d in enumerate(demandes):
            def attente(s, k=k, d=d):
                if etat:
                    etat(f"Image {k + 1} sur {n} ({d.libelle}) : ComfyUI dessine… {int(s)} s")
            attente(0)
            try:
                graine = random.randint(1, 2 ** 48)
                sorties = serveur.executer(construire_workflow(reglages, d.prompt, graine), attente, arret)
                contenu = serveur.telecharger_image(sorties[0])
                images.append(_enregistrer(contenu, dossier / f"{d.cle}.png"))
            except Arrete:
                problemes.append(f"Génération arrêtée : {n - k} image(s) non dessinée(s).")
                break
            except ErreurForfait as e:
                problemes.append(f"{d.libelle} ({d.cle}) : {e}")
                if e.bloquante:
                    if n - k - 1:
                        problemes.append(f"{n - k - 1} image(s) suivante(s) non tentée(s).")
                    break
            except OSError as e:
                problemes.append(f"{d.libelle} ({d.cle}) : ComfyUI ne répond plus ({e}).")
                break
    except Arrete:
        problemes.append("Génération arrêtée.")
    except ErreurForfait as e:
        problemes.append(str(e))
    finally:
        if reglages.comfyui_arreter_apres:
            serveur.arreter()
    return images, problemes


def _enregistrer(contenu: bytes, chemin: Path) -> Path:
    import io
    with Image.open(io.BytesIO(contenu)) as img:
        img.load()
        (img.convert("RGBA") if "A" in img.getbands() or img.mode == "P" else img.convert("RGB")).save(chemin)
    return chemin


def verifier(reglages: Reglages) -> str:
    """Compte rendu en quelques lignes (réglages, install.bat)."""
    inst = installation(reglages.comfyui_dossier)
    serveur = Serveur(reglages)
    lignes = []
    if serveur.repond():
        lignes.append(f"ComfyUI répond à {serveur.url}.")
    if inst is None:
        if not lignes:
            raise ErreurForfait("ComfyUI introuvable : indiquez son dossier ou lancez l'installation.",
                                bloquante=True)
    else:
        python = choisir_python(inst, reglages.comfyui_python)
        lignes.append(f"ComfyUI trouvé : {inst.comfy}" + (" (portable)" if inst.portable else ""))
        lignes.append(f"  Python : {python}" if python else
                      "  Python introuvable : indiquez le python.exe de ComfyUI dans le champ « Python de ComfyUI ».")
        for cle, m in MODELES.items():
            manque = modeles_presents(inst, cle)
            etat_m = "complet" if not manque else ("absent" if len(manque) == len(m.fichiers)
                                                   else f"incomplet ({len(manque)} fichier(s) manquant(s))")
            lignes.append(f"  • {m.libelle} : {etat_m}")
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# Installation : ComfyUI portable et téléchargement des modèles
# ---------------------------------------------------------------------------
def _taille(octets: float) -> str:
    return f"{octets / 1e9:.1f} Go" if octets >= 1e9 else f"{octets / 1e6:.0f} Mo"


def telecharger(url: str, chemin: Path, jeton: str = "", afficher: Callable[[str], None] = print,
                essais: int = 5) -> Path:
    """Téléchargement avec reprise (fichier .part) ; ne refait rien si le fichier est déjà là."""
    chemin = Path(chemin)
    if chemin.is_file():
        return chemin
    chemin.parent.mkdir(parents=True, exist_ok=True)
    partiel = chemin.with_name(chemin.name + ".part")
    for essai in range(1, essais + 1):
        deja = partiel.stat().st_size if partiel.exists() else 0
        entetes = {"User-Agent": "WhiteboardStudio"}
        if deja:
            entetes["Range"] = f"bytes={deja}-"
        if jeton:
            entetes["Authorization"] = f"Bearer {jeton}"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=entetes), timeout=60) as r:
                if deja and r.status != 206:
                    deja = 0  # le serveur ignore la reprise : on recommence
                total = deja + int(r.headers.get("Content-Length") or 0)
                debut, recu, dernier = time.monotonic(), 0, 0.0
                with open(partiel, "ab" if deja else "wb") as f:
                    while True:
                        bloc = r.read(4 * 1024 * 1024)
                        if not bloc:
                            break
                        f.write(bloc)
                        recu += len(bloc)
                        maintenant = time.monotonic()
                        if maintenant - dernier > 0.5:
                            dernier = maintenant
                            vitesse = recu / max(0.1, maintenant - debut)
                            pct = f" ({(deja + recu) * 100 / total:4.1f} %)" if total else ""
                            afficher(f"\r    {chemin.name[:46]:<46} {_taille(deja + recu)} / "
                                     f"{_taille(total) if total else '?'}{pct}  {vitesse / 1e6:.0f} Mo/s   ")
            if total and partiel.stat().st_size < total:
                raise OSError("téléchargement incomplet")
            partiel.replace(chemin)
            afficher(f"\r    {chemin.name[:46]:<46} {_taille(chemin.stat().st_size)} : terminé.{' ' * 30}\n")
            return chemin
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise ErreurForfait(
                    "Accès refusé par Hugging Face. Ce modèle demande d'accepter sa licence sur sa page (bouton "
                    "« Agree and access repository »), puis un jeton de lecture (huggingface.co › Settings › "
                    "Access Tokens).", bloquante=True) from e
            if e.code == 416 and partiel.exists():  # déjà complet
                partiel.replace(chemin)
                return chemin
            erreur = e
        except OSError as e:
            erreur = e
        afficher(f"\n    Coupure ({erreur}) : nouvelle tentative {essai}/{essais}…\n")
        time.sleep(min(30, 3 * essai))
    raise ErreurForfait(f"Téléchargement impossible de {chemin.name} : {erreur}")


def _sept_zip() -> str | None:
    for p in (shutil.which("7z"), shutil.which("7za"),
              Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "7-Zip" / "7z.exe",
              Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "7-Zip" / "7z.exe"):
        if p and Path(p).is_file():
            return str(p)
    return None


def extraire_7z(archive: Path, destination: Path, afficher: Callable[[str], None] = print) -> None:
    exe = _sept_zip()
    if exe is None and sys.platform == "win32" and shutil.which("winget"):
        afficher("    7-Zip est nécessaire pour décompresser ComfyUI : installation avec winget…\n")
        subprocess.run(["winget", "install", "-e", "--id", "7zip.7zip", "--silent",
                        "--accept-package-agreements", "--accept-source-agreements"], check=False)
        exe = _sept_zip()
    if exe:
        r = subprocess.run([exe, "x", "-y", f"-o{destination}", str(archive)], stdout=subprocess.DEVNULL)
        if r.returncode == 0:
            return
    # Dernier recours : le tar de Windows 10/11 (libarchive) lit aussi le 7z
    destination.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["tar", "-xf", str(archive), "-C", str(destination)])
    if r.returncode != 0:
        raise ErreurForfait(f"Impossible de décompresser {archive.name}. Installez 7-Zip (https://7-zip.org) "
                            "puis relancez l'installation.", bloquante=True)


def installer_comfyui(parent: Path, afficher: Callable[[str], None] = print) -> Installation:
    """Télécharge et décompresse ComfyUI portable (NVIDIA) dans `parent`/ComfyUI_windows_portable."""
    parent = Path(parent)
    deja = installation(parent / "ComfyUI_windows_portable")
    if deja:
        return deja
    parent.mkdir(parents=True, exist_ok=True)
    archive = parent / "ComfyUI_windows_portable_nvidia.7z"
    afficher("  Téléchargement de ComfyUI portable (environ 2 Go)…\n")
    telecharger(URL_PORTABLE, archive, afficher=afficher)
    afficher("  Décompression (quelques minutes)…\n")
    extraire_7z(archive, parent, afficher)
    inst = installation(parent / "ComfyUI_windows_portable") or installation(parent)
    if inst is None:
        raise ErreurForfait(f"ComfyUI décompressé, mais introuvable dans {parent}.", bloquante=True)
    archive.unlink(missing_ok=True)
    return inst


def telecharger_modele(inst: Installation, cle: str, jeton: str = "",
                       afficher: Callable[[str], None] = print) -> None:
    for f in MODELES[cle].fichiers:
        if _fichier_present(inst, f):
            afficher(f"    {f.nom[:46]:<46} déjà présent.\n")
            continue
        telecharger(f.url, inst.modeles / f.dossier / f.nom, jeton, afficher)


def mettre_a_jour(inst: Installation) -> bool:
    script = inst.racine / "update" / "update_comfyui.bat"
    if not script.is_file():
        return False
    subprocess.run(["cmd", "/c", str(script)], cwd=str(script.parent), input="\n\n\n", text=True)
    return True


def _gpu() -> str:
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=15)
        return r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _libre(dossier: Path) -> float:
    d = Path(dossier)
    while not d.exists() and d.parent != d:
        d = d.parent
    try:
        return shutil.disk_usage(d).free
    except OSError:
        return 0


@dataclass
class Choix:
    """Réponses de l'installation (questions posées une par une, ou passées en options)."""
    dossier: str = ""                          # ComfyUI existant ou dossier où installer
    modeles: list[str] = field(default_factory=list)
    jeton: str = ""
    moteur_par_defaut: bool = False
    mise_a_jour: bool = False


def _oui(question: str, defaut: bool = True) -> bool:
    suffixe = tr("[Y/n]") if defaut else tr("[y/N]")
    while True:
        try:
            r = input(f"{question} {suffixe} ").strip().lower()
        except EOFError:
            return defaut
        if not r:
            return defaut
        if r[0] in "oy" or r in ("s", "si"):     # o : oui, y : yes, s : sí (initiale affichée en espagnol)
            return True
        if r[0] == "n":
            return False


def installer_interactif(reglages: Reglages, choix: Choix | None = None, questions: bool = True) -> int:
    """L'installation proposée par install.bat. Renvoie 0 si ComfyUI est prêt."""
    afficher = lambda m: (sys.stdout.write(m), sys.stdout.flush())  # noqa: E731
    choix = choix or Choix()
    gpu = _gpu()
    print(tr("  Graphics card: {gpu}", gpu=gpu) if gpu else
          tr("  No NVIDIA card detected (nvidia-smi missing): ComfyUI portable targets NVIDIA cards."))

    # 1. ComfyUI : existant ou à installer
    inst = installation(choix.dossier) if choix.dossier else None
    if inst is None and questions:
        for trouve in detecter(reglages):
            if _oui(tr("  ComfyUI found in {path}. Use it (shared models)?", path=trouve.racine)):
                inst = trouve
                break
    if inst is None:
        parent = Path(choix.dossier) if choix.dossier else dossier_par_defaut().parent
        if questions and not choix.dossier:
            cible = parent / "ComfyUI_windows_portable"
            print(tr("\n  ComfyUI will be installed in {path}", path=cible))
            print(tr("  (free space: {free} ; plan for 25 GB for the images, 65 GB with the video)",
                     free=_taille(_libre(parent))))
            try:
                autre = input(tr("  Enter to accept, or type another folder: ")).strip().strip('"')
            except EOFError:
                autre = ""
            if autre:
                parent = Path(autre)
            if not _oui(tr("  Install ComfyUI now?")):
                print(tr("  ComfyUI not installed: illustrations remain possible with ChatGPT."))
                return 10
        try:
            inst = installer_comfyui(parent, afficher)
        except ErreurForfait as e:
            print(f"\n  {e}")
            return 20
        print(tr("  ComfyUI installed: {path}", path=inst.racine))
    elif questions and inst.portable and (inst.racine / "update" / "update_comfyui.bat").is_file():
        choix.mise_a_jour = _oui(tr("  Update ComfyUI (recommended for FLUX.2 Klein and LTX-2.5)?"), False)
    if choix.mise_a_jour:
        print(tr("  Updating ComfyUI…"))
        mettre_a_jour(inst)
    print(tr("  Looking for ComfyUI's Python (a few seconds)…"))
    python = choisir_python(inst, reglages.comfyui_python)
    if python is None and questions:
        print(tr("  The Python that runs this ComfyUI cannot be found (no python_embeded or venv next to it)."))
        try:
            saisi = input(tr("  Path of its python.exe (Enter to skip): ")).strip().strip('"')
        except EOFError:
            saisi = ""
        if saisi and Path(saisi).is_file():
            reglages.comfyui_python = saisi
            python = Path(saisi)
    print(tr("  ComfyUI Python: {path}", path=python) if python else
          tr("  ComfyUI Python not found: enter it later in the AI and voice settings › ComfyUI."))
    reglages.comfyui_dossier = str(inst.racine)
    reglages.enregistrer()

    # 2. Les modèles
    if questions and not choix.modeles:
        print(tr("\n  Models to download (files already present are kept):"))
        for cle, m in MODELES.items():
            manque = modeles_presents(inst, cle)
            if not manque:
                print(tr("    • {name}: already installed.", name=tr(m.libelle)))
                choix.modeles.append(cle)
                continue
            taille = sum(f.go for f in manque)
            print(tr("\n    • {name} — {size} GB\n      {description}", name=tr(m.libelle),
                     size=f"{taille:.0f}", description=tr(m.description)))
            if m.restreint:
                print(tr("      Access to accept first on {page} (Hugging Face account, read token).",
                         page=m.page))
            if _oui(tr("      Download it?"), defaut=(cle == "z-image-turbo" or m.genre == "video")):
                choix.modeles.append(cle)
    a_telecharger = [c for c in choix.modeles if c in MODELES and modeles_presents(inst, c)]
    besoin = sum(f.go for c in a_telecharger for f in modeles_presents(inst, c)) * 1e9
    if besoin and _libre(inst.modeles) < besoin + 2e9:
        print(tr("\n  Warning: {size} to download, only {free} free.", size=_taille(besoin),
                 free=_taille(_libre(inst.modeles))))
        if questions and not _oui(tr("  Continue anyway?"), False):
            return 20
    jeton = choix.jeton or os.environ.get("HF_TOKEN", "")
    code = 0
    for cle in a_telecharger:
        m = MODELES[cle]
        if m.restreint and not jeton and questions:
            print(tr("\n  {name}: accept the license on {page}, then paste a read token",
                     name=tr(m.libelle), page=m.page))
            print(tr("  (huggingface.co › Settings › Access Tokens). Enter alone to skip this model."))
            try:
                jeton = input(tr("  Hugging Face token: ")).strip()
            except EOFError:
                jeton = ""
            if not jeton:
                print(tr("  {name} skipped.", name=tr(m.libelle)))
                continue
        print(tr("\n  {name}:", name=tr(m.libelle)))
        try:
            telecharger_modele(inst, cle, jeton if m.restreint else "", afficher)
        except ErreurForfait as e:
            print(f"\n  {e}")
            code = 20
            if e.bloquante and not m.restreint:
                break

    # 3. Réglages
    images = [c for c in MODELES_IMAGES if not modeles_presents(inst, c)]
    if images:
        if reglages.comfyui_modele not in images and reglages.comfyui_modele != "perso":
            reglages.comfyui_modele = images[0]
        if choix.moteur_par_defaut:  # seulement sur demande (option --par-defaut) : ChatGPT reste le défaut
            reglages.moteur_images = "comfyui"
        reglages.enregistrer()
        nom = (tr(MODELES[reglages.comfyui_modele].libelle) if reglages.comfyui_modele in MODELES
               else tr("custom workflow"))
        print(tr("\n  ComfyUI is ready ({name}). To use it, check “Use ComfyUI (local)” next to the Draw button.",
                 name=nom))
    else:
        print(tr("\n  No complete image model: run “python -m whiteboard comfyui installer” again later."))
        code = max(code, 10)
    return code
