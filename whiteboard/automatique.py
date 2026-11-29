"""Pilote automatique : du texte à la vidéo finie, sans intervention.

    texte → scénario (Claude ou Ollama) → scènes → illustrations (ComfyUI ou ChatGPT)
          → voix off (Qwen3-TTS) → vidéo MP4 + miniature + fiche de publication

L'interface enchaîne les mêmes étapes avec ses propres boutons (Assistant IA › « Tout
automatiser ») ; ce module sert à la ligne de commande (`python -m whiteboard auto texte.txt`)
et fournit ce qui est commun aux deux : le dossier du projet et le choix des scènes.

Une étape qui échoue n'arrête pas les suivantes quand elles restent possibles : sans
illustrations, la vidéo garde les cliparts ; sans voix off, elle est muette mais complète.
"""
from __future__ import annotations

import re
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from .config import Reglages
from .projet import Projet

ETAPES = ("illustrations", "voix", "video")


def nom_court(texte: str, longueur: int = 40) -> str:
    """« Le thé : une histoire » → « le-the-une-histoire »."""
    t = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode("ascii").lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:longueur].rstrip("-") or "video"


def titre_du_projet(projet: Projet) -> str:
    titres = (projet.publication or {}).get("titres_youtube") or []
    if titres and str(titres[0]).strip():
        return str(titres[0]).strip()
    from .illustrations import sujet_par_defaut
    return sujet_par_defaut(projet) or "video"


def dossier_videos() -> Path:
    """Documents\\Whiteboard Studio (ou ~/Whiteboard Studio s'il n'y a pas de dossier Documents)."""
    maison = Path.home()
    documents = next((d for d in (maison / "Documents", maison / "Mes documents") if d.is_dir()), maison)
    return documents / "Whiteboard Studio"


def chemin_projet_auto(projet: Projet, racine: str | Path | None = None) -> Path:
    """Un dossier neuf par vidéo : <racine>/<date>-<titre>/<titre>.json."""
    nom = nom_court(titre_du_projet(projet))
    base = Path(racine) if racine else dossier_videos()
    dossier = base / f"{datetime.now():%Y-%m-%d}-{nom}"
    n = 2
    while dossier.exists() and any(dossier.iterdir()):
        dossier = base / f"{datetime.now():%Y-%m-%d}-{nom}-{n}"
        n += 1
    return dossier / f"{nom}.json"


def scenes_a_illustrer(projet: Projet) -> list[int]:
    from . import illustrations as I
    return [i for i, s in enumerate(projet.scenes) if I.illustrable(s) and I.coche_par_defaut(s)]


@dataclass
class Bilan:
    projet: Path | None = None
    video: Path | None = None
    miniature: Path | None = None
    lignes: list[str] = field(default_factory=list)   # compte rendu, étape par étape
    ok: bool = True

    def note(self, texte: str) -> None:
        self.lignes.append(texte)


def tout_faire(texte: str, reglages: Reglages, *, duree: float = 3, ton: str = "", short: bool = False,
               redacteur: str = "claude", moteur: str | None = None, etapes: tuple[str, ...] = ETAPES,
               racine: str | Path | None = None, sortie: str | Path | None = None,
               afficher: Callable[[str], None] = print) -> Bilan:
    """Toute la chaîne, en ligne de commande. `sortie` : chemin du projet JSON (sinon dossier automatique)."""
    from . import comfyui, forfait
    from . import illustrations as I
    from .ia import construire_prompt, projet_depuis_ia

    bilan = Bilan()
    debut = time.time()

    # 1. Scénario
    prompt = construire_prompt(texte, duree, ton, short=short)
    afficher(f"1. Scénario rédigé par {'Claude' if redacteur == 'claude' else 'Ollama'}…")
    try:
        if redacteur == "claude":
            reponse = forfait.generer_claude(prompt, reglages,
                                             lambda s: afficher(f"\r   Claude rédige… {int(s)} s   "))
        else:
            from .ollama import generer
            reponse = generer(prompt, reglages, lambda t, st: afficher(f"\r   {st.caracteres} caractères   "))
        projet, remarques = projet_depuis_ia(reponse, short=short)
    except Exception as e:  # noqa: BLE001 — sans scénario, rien d'autre n'est possible
        bilan.ok = False
        bilan.note(f"Scénario : échec ({e}).")
        return bilan
    chemin = Path(sortie) if sortie else chemin_projet_auto(projet, racine)
    projet.enregistrer(chemin)
    bilan.projet = chemin
    bilan.note(f"Scénario : {len(projet.scenes)} scène(s)" + (f", {len(remarques)} correction(s) automatique(s)"
                                                              if remarques else "") + f" → {chemin}")
    afficher(f"\n   {bilan.lignes[-1]}\n")

    # 2. Illustrations
    if "illustrations" in etapes:
        moteur = moteur or reglages.moteur_images
        indices = scenes_a_illustrer(projet)
        if not indices:
            bilan.note("Illustrations : aucune scène à illustrer.")
        else:
            afficher(f"2. Illustrations ({comfyui.LIBELLES_MOTEURS.get(moteur, moteur)})…\n")
            demandes = I.preparer(projet, indices)
            dossier = chemin.parent / f"{chemin.stem}_illustrations"
            if moteur == "comfyui":
                a_faire, generer_images = comfyui.plan_prompts(projet, demandes, reglages.comfyui_style), \
                    comfyui.generer_illustrations
            else:
                a_faire = [forfait.Demande(d.cle, f"scène {d.index + 1}",
                                           I.prompt_image(projet, d, reglages.style_illustrations)) for d in demandes]
                generer_images = forfait.generer_illustrations
            images, problemes = generer_images(a_faire, dossier, reglages, lambda m: afficher(f"\r   {m:<70}"))
            if images:
                I.charger(projet, images, dossier)
                projet.enregistrer(chemin)
            bilan.note(f"Illustrations : {len(images)} sur {len(demandes)}."
                       + ("".join(f"\n  • {p}" for p in problemes[:6])))
            afficher(f"\n   {bilan.lignes[-1]}\n")

    # 3. Voix off
    if "voix" in etapes:
        from . import tts
        afficher("3. Voix off (Qwen3-TTS)…\n")
        try:
            tts.verifier_reglages(reglages)
            dossier = chemin.parent / f"{chemin.stem}_voix"
            largeur = max(2, len(str(len(projet.scenes))))
            empreintes = {i: tts.empreinte(s.narration, reglages) for i, s in enumerate(projet.scenes)
                          if s.narration.strip()}
            phrases = [tts.Phrase(projet.scenes[i].narration.strip(), str(dossier / f"{i + 1:0{largeur}d}.wav"), i)
                       for i in empreintes]
            faits = tts.generer(phrases, reglages, lambda m: m.get("etat") == "fait" and afficher(
                f"\r   scène {m['cle'] + 1} : {m['duree']} s      "), persistant=False)
            for f in faits:
                sc = projet.scenes[f["cle"]]
                sc.audio, sc.caler_sur_audio, sc.audio_empreinte = f["fichier"], True, empreintes[f["cle"]]
            projet.enregistrer(chemin)
            bilan.note(f"Voix off : {len(faits)} sur {len(phrases)}.")
        except Exception as e:  # noqa: BLE001 — la vidéo se fait quand même, sans voix
            bilan.note(f"Voix off : non générées ({e}).")
        afficher(f"\n   {bilan.lignes[-1]}\n")

    # 4. Vidéo, miniature et fiche de publication
    if "video" in etapes:
        from . import publication as P
        from .rendu import exporter
        afficher("4. Vidéo…\n")
        video = chemin.with_suffix(".mp4")
        try:
            exporter(projet, str(video), lambda f, m: afficher(f"\r   {f * 100:5.1f} %  {m[:50]:<50}"))
            bilan.video = video
            bilan.note(f"Vidéo : {video}")
            if projet.scenes:
                png = video.with_name(video.stem + "_miniature.png")
                P.exporter_miniature(projet, P.scene_miniature(projet), str(png))
                bilan.miniature = png
        except Exception as e:  # noqa: BLE001
            bilan.ok = False
            bilan.note(f"Vidéo : échec ({e}).")
        afficher(f"\n   {bilan.lignes[-1]}\n")
    bilan.note(f"Terminé en {int((time.time() - debut) // 60)} min {int((time.time() - debut) % 60):02d} s.")
    return bilan
