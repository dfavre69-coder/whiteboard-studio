"""Génération des voix off avec Qwen3-TTS.

Ce script est exécuté par l'interpréteur Python de l'environnement où
« qwen-tts » et PyTorch sont installés (pas celui de Whiteboard Studio).
Il n'importe de Whiteboard Studio que ``i18n`` (bibliothèque standard seulement), pour donner à ses
messages la langue de l'interface envoyée avec chaque travail, et signale son avancement par des
lignes JSON sur la sortie standard.

Deux façons de l'utiliser :

    python tts_worker.py travail.json   → un seul travail, puis le processus s'arrête
    python tts_worker.py --serveur      → reste ouvert, garde le modèle en mémoire et lit
                                          les travaux un par un (une ligne JSON chacun)
                                          sur l'entrée standard

Pour aller vite, les phrases sont générées par lots (la carte graphique en traite
plusieurs à la fois), en regroupant les phrases de longueur voisine. Si la
mémoire vidéo manque, la taille des lots est réduite automatiquement.
"""
import json
import os
import sys
import time
import traceback
from pathlib import Path

# Script lancé seul, par l'interpréteur d'un autre environnement Python : aucun import relatif n'est possible.
# Le dossier du paquet n'est ajouté au chemin que le temps d'importer i18n : il est retiré aussitôt, pour que
# whiteboard/config.py, whiteboard/video.py… n'ombragent pas les imports de premier niveau de l'environnement Qwen.
_chemin_paquet = str(Path(__file__).parent)
sys.path.insert(0, _chemin_paquet)
try:
    import i18n  # noqa: E402  (après le sys.path)
finally:
    del sys.path[0]

_MODELE = {"cle": None, "tts": None}
_INVITE = {"cle": None, "invite": None}


def signaler(**d):
    sys.stdout.write(json.dumps(d, ensure_ascii=False) + "\n")
    sys.stdout.flush()


class ErreurTravail(Exception):
    pass


def charger_modele(t):
    import torch
    from qwen_tts import Qwen3TTSModel

    appareil = t.get("appareil") or "cuda:0"
    if appareil.startswith("cuda") and not torch.cuda.is_available():
        signaler(etat="info", message=i18n.tr("CUDA graphics card unavailable: "
                                              "computing on the processor (slow)."))
        appareil = "cpu"
    nom_precision = t.get("precision") or "bfloat16"
    if appareil == "cpu":
        nom_precision = "float32"
    cle = (t["modele"], appareil, nom_precision)
    if _MODELE["cle"] == cle:
        return _MODELE["tts"]
    if _MODELE["tts"] is not None:  # autre modèle demandé : on libère l'ancien
        _MODELE["tts"] = None
        _INVITE["cle"] = None
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    precision = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}[nom_precision]
    signaler(etat="chargement", message=i18n.tr("Loading the model {model} on {device}…",
                                                model=t["modele"], device=appareil))
    debut = time.time()
    tts = Qwen3TTSModel.from_pretrained(t["modele"], device_map=appareil, dtype=precision)
    _MODELE.update(cle=cle, tts=tts)
    signaler(etat="pret", message=i18n.tr("Model loaded in {seconds} s (type: {kind}).",
                                          seconds=f"{time.time() - debut:.0f}",
                                          kind=getattr(tts.model, "tts_model_type", "base")))
    return tts


def invite_clonage(tts, t):
    ref = t.get("voix_reference") or ""
    if not ref or not os.path.exists(ref):
        raise ErreurTravail(i18n.tr("This model clones a voice: indicate a reference audio clip "
                                   "in the settings."))
    texte_ref = (t.get("texte_reference") or "").strip()
    cle = (_MODELE["cle"], ref, os.path.getmtime(ref), texte_ref)
    if _INVITE["cle"] != cle:  # l'empreinte de la voix n'est calculée qu'une fois
        _INVITE.update(cle=cle, invite=tts.create_voice_clone_prompt(
            ref_audio=ref, ref_text=texte_ref or None, x_vector_only_mode=not texte_ref))
    return _INVITE["invite"]


def _manque_memoire(e) -> bool:
    import torch
    return isinstance(e, getattr(torch.cuda, "OutOfMemoryError", ())) or "out of memory" in str(e).lower()


def _langue_du_travail(t) -> None:
    """Messages dans la langue de l'interface au moment de l'envoi du travail ; français si elle est absente."""
    i18n.definir_langue(t.get("langue_interface") or "fr")


def _locuteur(tts, t) -> str:
    """Locuteur des modèles « CustomVoice » : celui des réglages, sinon le premier que le modèle propose.

    Qwen3-TTS (paquet « qwen-tts » 0.1.1) n'associe aucun locuteur à une langue : `get_supported_speakers()`
    liste, en minuscules et par ordre alphabétique, les locuteurs du modèle (issus de sa configuration), et
    chacun d'eux parle toutes les langues prises en charge — la langue est donnée à part, par `language=`.
    Il n'y a donc pas de « premier locuteur de la langue » à choisir pour l'anglais ou l'espagnol : le premier
    de la liste convient pour toutes, comme pour le français depuis l'origine.
    """
    return t.get("locuteur") or (tts.get_supported_speakers() or [""])[0]


def traiter(t, ident=None):
    """Génère toutes les phrases d'un travail."""
    import numpy as np
    import soundfile as sf
    import torch

    _langue_du_travail(t)   # avant le moindre message
    debut_travail = time.time()
    tts = charger_modele(t)
    type_modele = getattr(tts.model, "tts_model_type", "base")
    langue = t.get("langue") or "Auto"
    reglages = {}
    if t.get("temperature"):
        reglages["temperature"] = float(t["temperature"])
    invite = invite_clonage(tts, t) if type_modele == "base" else None
    locuteur = _locuteur(tts, t) if type_modele == "custom_voice" else ""

    phrases = sorted(enumerate(t["phrases"]), key=lambda p: -len(p[1]["texte"]))  # longueurs voisines ensemble
    lot = max(1, int(t.get("lot") or 1))
    i, faites, duree_totale = 0, 0, 0.0
    while i < len(phrases):
        groupe = phrases[i:i + lot]
        textes = [p["texte"] for _, p in groupe]
        debut = time.time()
        try:
            if type_modele == "base":
                wavs, sr = tts.generate_voice_clone(text=textes, language=[langue] * len(textes),
                                                    voice_clone_prompt=invite, **reglages)
            elif type_modele == "custom_voice":
                wavs, sr = tts.generate_custom_voice(text=textes, speaker=[locuteur] * len(textes),
                                                     language=[langue] * len(textes),
                                                     instruct=[t.get("consigne") or ""] * len(textes)
                                                     if t.get("consigne") else None, **reglages)
            else:  # voice_design
                wavs, sr = tts.generate_voice_design(text=textes, instruct=[t.get("consigne") or ""] * len(textes),
                                                     language=[langue] * len(textes), **reglages)
        except Exception as e:  # noqa: BLE001
            if _manque_memoire(e) and lot > 1:
                lot = max(1, lot // 2)
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                signaler(etat="info", id=ident, message=i18n.tr("Not enough video memory: batches reduced "
                                                                 "to {n}.", n=lot))
                continue
            raise
        secondes = (time.time() - debut) / len(groupe)
        for (index, p), wav in zip(groupe, wavs):
            audio = np.asarray(wav, dtype=np.float32)
            os.makedirs(os.path.dirname(os.path.abspath(p["sortie"])), exist_ok=True)
            sf.write(p["sortie"], audio, sr)
            duree = len(audio) / sr
            duree_totale += duree
            faites += 1
            signaler(etat="fait", id=ident, index=index, cle=p.get("cle"), fichier=p["sortie"],
                     duree=round(duree, 2), secondes=round(secondes, 1), faites=faites, total=len(phrases))
        i += len(groupe)
    signaler(etat="termine", id=ident, duree_audio=round(duree_totale, 1),
             secondes=round(time.time() - debut_travail, 1), lot=lot)


def serveur():
    """Les travaux arrivent ligne par ligne. Le salut part avec le premier travail, dans sa langue : avant lui,
    la langue de l'interface n'est pas encore connue (rien ne l'affiche : c'est un repère de démarrage)."""
    salue = False
    for ligne in sys.stdin:
        ligne = ligne.strip()
        if not ligne:
            continue
        try:
            t = json.loads(ligne)
        except ValueError:
            continue
        if t.get("commande") == "quitter":
            break
        ident = t.get("id")
        try:
            _langue_du_travail(t)
            if not salue:
                signaler(etat="serveur", message=i18n.tr("Qwen3-TTS ready to receive jobs."))
                salue = True
            traiter(t, ident)
        except ErreurTravail as e:
            signaler(etat="erreur", id=ident, message=str(e))
        except Exception as e:  # noqa: BLE001
            signaler(etat="erreur", id=ident, message=i18n.tr("{name}: {error}", name=type(e).__name__, error=e),
                     details=traceback.format_exc())


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    i18n.definir_langue("fr")   # en attente du premier travail, qui apporte la langue de l'interface
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "--serveur":
            serveur()
        else:
            with open(sys.argv[1], encoding="utf-8") as f:
                traiter(json.load(f))
    except (ErreurTravail, SystemExit) as e:
        signaler(etat="erreur", message=str(e))
        sys.exit(1)
    except Exception as e:  # noqa: BLE001
        signaler(etat="erreur", message=i18n.tr("{name}: {error}", name=type(e).__name__, error=e),
                 details=traceback.format_exc())
        sys.exit(1)
