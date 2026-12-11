"""Pilotage de Qwen3-TTS depuis Whiteboard Studio.

Qwen3-TTS (PyTorch, CUDA…) vit dans son propre environnement Python : Whiteboard
Studio lance `tts_worker.py` avec l'interpréteur de cet environnement.

Pour la vitesse :
- le script génère plusieurs phrases à la fois (lots) ;
- pendant une session, il reste ouvert et garde le modèle chargé : une deuxième
  génération démarre immédiatement. Il s'arrête de lui-même après quelques minutes
  d'inactivité, ce qui libère la mémoire vidéo (pour Ollama, par exemple) ;
- chaque voix générée porte une empreinte (texte + réglages de voix) : seules les
  narrations modifiées sont regénérées.
"""
from __future__ import annotations

import atexit
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from .config import Reglages
from .i18n import langue_courante, tr

if TYPE_CHECKING:
    from .projet import Projet

SCRIPT_TRAVAIL = Path(__file__).parent / "tts_worker.py"
_CREATION = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


class ErreurTTS(RuntimeError):
    pass


class Annule(Exception):
    pass


@dataclass
class Phrase:
    texte: str
    sortie: str
    cle: object = None   # identifiant libre (ex. index de la scène)


LANGUE_PAR_PROJET = {"fr": "French", "en": "English", "es": "Spanish"}   # langue du projet → nom compris par Qwen3-TTS


def langue_tts(reglages: Reglages, projet: Projet | None) -> str:
    """Langue parlée par la voix off : le réglage explicite (tout config.json existant contient « French », son ancien
    défaut), sinon celle du projet. Sans projet — ou projet d'une langue inconnue — : français, comme avant."""
    return reglages.tts_langue or LANGUE_PAR_PROJET.get(getattr(projet, "langue", None), "French")


def verifier_reglages(r: Reglages) -> None:
    if not r.tts_python or not Path(r.tts_python).exists():
        raise ErreurTTS(tr("In “AI and voice settings”, indicate the python.exe of the environment where "
                          "Qwen3-TTS is installed (for example …\\qwen_env\\Scripts\\python.exe)."))
    if "base" in r.tts_modele.lower() and not (r.tts_voix_reference and Path(r.tts_voix_reference).exists()):
        raise ErreurTTS(tr("The “Base” model clones a voice: choose a reference audio clip "
                          "(10 to 20 seconds of clear speech) in “AI and voice settings”."))


def empreinte(texte: str, r: Reglages, projet: Projet | None = None) -> str:
    """Identifie une voix off : si le texte ou un réglage de voix change, l'empreinte change.

    `projet` est celui de la narration : sa langue est parlée quand `r.tts_langue` est vide. C'est la langue
    résolue qui entre dans l'empreinte, à la place du réglage : avec « French » (fichiers existants) ou un projet
    français, elle est identique à celle d'avant — les voix off déjà générées restent à jour. Le locuteur est
    celui des réglages ; quand il est vide, tts_worker.py prend le premier du modèle, quelle que soit la langue
    (Qwen3-TTS n'associe aucun locuteur à une langue) : la langue suffit donc à l'identifier.
    """
    ref = Path(r.tts_voix_reference) if r.tts_voix_reference else None
    infos_ref = (str(ref), ref.stat().st_mtime, ref.stat().st_size) if ref and ref.exists() else None
    contenu = json.dumps([texte.strip(), r.tts_modele, langue_tts(r, projet), infos_ref, r.tts_texte_reference.strip(),
                          r.tts_locuteur, r.tts_consigne, r.tts_temperature], ensure_ascii=False)
    return hashlib.sha1(contenu.encode("utf-8")).hexdigest()[:16]


def diagnostiquer(r: Reglages) -> str:
    """Vérifie l'environnement Qwen3-TTS : versions, carte graphique."""
    if not r.tts_python or not Path(r.tts_python).exists():
        raise ErreurTTS(tr("Python interpreter not found."))
    code = ("import json, torch, qwen_tts, soundfile; "
            "print(json.dumps({'torch': torch.__version__, 'cuda': torch.cuda.is_available(), "
            "'gpu': torch.cuda.get_device_name(0) if torch.cuda.is_available() else '', "
            "'qwen_tts': getattr(qwen_tts, '__version__', None)}))")
    res = subprocess.run([r.tts_python, "-c", code], capture_output=True, text=True, encoding="utf-8",
                         errors="replace", timeout=180, **_CREATION)
    if res.returncode != 0:
        derniere = (res.stderr.strip().splitlines() or [tr("unknown error")])[-1]
        raise ErreurTTS(tr("This environment cannot run Qwen3-TTS: {detail}", detail=derniere))
    infos = json.loads(res.stdout.strip().splitlines()[-1])
    carte = (tr("graphics card: {gpu}", gpu=infos["gpu"]) if infos["cuda"]
             else tr("no CUDA graphics card (slow computation)"))
    version = infos["qwen_tts"] or tr("installed")   # qwen_tts sans __version__ : le mot suit la langue de l'interface
    return tr("OK — PyTorch {torch}, qwen-tts {qwen_tts}, {gpu}.",
              torch=infos["torch"], qwen_tts=version, gpu=carte)


def _travail(phrases: list[Phrase], r: Reglages, projet: Projet | None = None) -> dict:
    return {
        "modele": r.tts_modele, "appareil": r.tts_appareil, "precision": r.tts_precision,
        "langue": langue_tts(r, projet), "voix_reference": r.tts_voix_reference,
        "langue_interface": langue_courante(),   # langue des messages de tts_worker.py (« langue » = celle de la voix)
        "texte_reference": r.tts_texte_reference, "locuteur": r.tts_locuteur,
        "consigne": r.tts_consigne, "temperature": r.tts_temperature, "lot": r.tts_lot,
        "phrases": [{"texte": p.texte, "sortie": str(p.sortie), "cle": p.cle} for p in phrases],
    }


def _env() -> dict:
    return dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")


# ---------------------------------------------------------------------------
# Processus persistant : le modèle reste chargé entre deux générations
# ---------------------------------------------------------------------------
class ServeurTTS:
    def __init__(self):
        self._proc: subprocess.Popen | None = None
        self._python = ""
        self._verrou = threading.Lock()
        self._minuteur: threading.Timer | None = None
        self._erreurs: list[str] = []
        self._numero = 0

    @property
    def actif(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _demarrer(self, python: str) -> None:
        self.arreter()
        self._erreurs = []
        self._proc = subprocess.Popen([python, "-u", str(SCRIPT_TRAVAIL), "--serveur"], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                      encoding="utf-8", errors="replace", env=_env(), **_CREATION)
        self._python = python
        proc = self._proc
        threading.Thread(target=lambda: [self._erreurs.append(l) for l in proc.stderr], daemon=True).start()

    def arreter(self) -> None:
        if self._minuteur is not None:
            self._minuteur.cancel()
            self._minuteur = None
        proc, self._proc = self._proc, None
        if proc is not None and proc.poll() is None:
            try:
                proc.stdin.write(json.dumps({"commande": "quitter"}) + "\n")
                proc.stdin.flush()
                proc.wait(timeout=5)
            except Exception:  # noqa: BLE001
                pass
            if proc.poll() is None:
                proc.kill()

    def _programmer_arret(self, minutes: float) -> None:
        if self._minuteur is not None:
            self._minuteur.cancel()
        if minutes > 0:
            self._minuteur = threading.Timer(minutes * 60, self.arreter)
            self._minuteur.daemon = True
            self._minuteur.start()
        else:
            self.arreter()

    def generer(self, phrases: list[Phrase], r: Reglages, evenement=None, arret=None,
                projet: Projet | None = None) -> list[dict]:
        with self._verrou:
            if self._minuteur is not None:
                self._minuteur.cancel()
            if not self.actif or self._python != r.tts_python:
                self._demarrer(r.tts_python)
            self._numero += 1
            ident = self._numero
            travail = dict(_travail(phrases, r, projet), commande="generer", id=ident)
            proc = self._proc
            try:
                proc.stdin.write(json.dumps(travail, ensure_ascii=False) + "\n")
                proc.stdin.flush()
            except OSError as e:
                self.arreter()
                raise ErreurTTS(tr("Qwen3-TTS does not respond: {error}", error=e)) from e
            faits, erreur, fini = [], None, False
            surveillance = None
            if arret is not None:  # l'annulation arrête le processus (le modèle sera rechargé)
                def guetter():
                    while not fini and proc.poll() is None:
                        if arret.wait(0.2):
                            proc.kill()
                            return
                surveillance = threading.Thread(target=guetter, daemon=True)
                surveillance.start()
            try:
                for ligne in proc.stdout:
                    ligne = ligne.strip()
                    if not ligne.startswith("{"):
                        continue
                    try:
                        msg = json.loads(ligne)
                    except ValueError:
                        continue
                    if msg.get("id") not in (None, ident):
                        continue
                    if evenement:
                        evenement(msg)
                    if msg.get("etat") == "fait":
                        faits.append(msg)
                    elif msg.get("etat") == "erreur":
                        erreur = msg.get("message", tr("unknown error"))
                        if msg.get("id") == ident:
                            break
                    elif msg.get("etat") == "termine" and msg.get("id") == ident:
                        break
            finally:
                fini = True
            if arret is not None and arret.is_set():
                self.arreter()
                raise Annule()
            if erreur is None and not self.actif:
                detail = ("".join(self._erreurs).strip().splitlines() or [tr("unexpected stop")])[-1]
                self.arreter()
                raise ErreurTTS(tr("Qwen3-TTS stopped: {detail}", detail=detail))
            if erreur is not None:
                if not self.actif:
                    self.arreter()
                raise ErreurTTS(tr("Qwen3-TTS failed: {detail}", detail=erreur))
            self._programmer_arret(r.tts_garder_minutes)
            return faits


_SERVEUR = ServeurTTS()
atexit.register(_SERVEUR.arreter)


def liberer() -> None:
    """Arrête le processus Qwen3-TTS (libère la mémoire vidéo)."""
    _SERVEUR.arreter()


def modele_charge() -> bool:
    return _SERVEUR.actif


def generer(phrases: list[Phrase], r: Reglages,
            evenement: Callable[[dict], None] | None = None,
            arret: threading.Event | None = None, persistant: bool | None = None,
            projet: Projet | None = None) -> list[dict]:
    """Génère les fichiers audio. `evenement` reçoit chaque message du script de travail.

    Renvoie la liste des messages « fait ». Par défaut, le modèle reste chargé entre deux
    appels si `r.tts_garder_minutes` > 0 (interface) ; la ligne de commande passe
    persistant=False. `projet` est celui des narrations : sa langue est parlée si `r.tts_langue`
    est vide (voir langue_tts).
    """
    verifier_reglages(r)
    if not phrases:
        return []
    if persistant is None:
        persistant = r.tts_garder_minutes > 0
    if persistant:
        return _SERVEUR.generer(phrases, r, evenement, arret, projet)
    return _generer_une_fois(phrases, r, evenement, arret, projet)


def _generer_une_fois(phrases, r, evenement, arret, projet=None) -> list[dict]:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(_travail(phrases, r, projet), f, ensure_ascii=False)
        chemin = f.name
    proc = subprocess.Popen([r.tts_python, "-u", str(SCRIPT_TRAVAIL), chemin], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=_env(),
                            **_CREATION)
    erreurs: list[str] = []
    threading.Thread(target=lambda: erreurs.extend(proc.stderr), daemon=True).start()
    faits, erreur = [], None
    try:
        for ligne in proc.stdout:
            if arret is not None and arret.is_set():
                proc.kill()
                raise Annule()
            ligne = ligne.strip()
            if not ligne.startswith("{"):
                continue
            try:
                msg = json.loads(ligne)
            except ValueError:
                continue
            if msg.get("etat") == "fait":
                faits.append(msg)
            elif msg.get("etat") == "erreur":
                erreur = msg.get("message", tr("unknown error"))
            if evenement:
                evenement(msg)
        code = proc.wait()
        if arret is not None and arret.is_set():
            raise Annule()
    finally:
        if proc.poll() is None:
            proc.kill()
        try:
            os.unlink(chemin)
        except OSError:
            pass
    if erreur or code != 0:
        detail = erreur or ("".join(erreurs).strip().splitlines() or [tr("exit code {code}", code=code)])[-1]
        raise ErreurTTS(tr("Qwen3-TTS failed: {detail}", detail=detail))
    return faits
