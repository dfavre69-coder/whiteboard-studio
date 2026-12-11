"""Claude et ChatGPT par leurs outils officiels en ligne de commande, connectés à l'abonnement.

Aucune clé API : Whiteboard Studio lance les programmes installés sur le PC, eux-mêmes
connectés au compte de l'utilisateur (« /login » dans Claude Code, « codex login »).

- Claude Code (`claude -p`) rédige le scénario : il reçoit le même prompt que celui qu'on
  colle d'habitude dans une IA, et renvoie le JSON des scènes.
- Codex (`codex exec`, outil de génération d'images « $imagegen ») dessine les illustrations,
  une par une, avec ChatGPT Images.

Les variables d'environnement de clés API (ANTHROPIC_API_KEY, OPENAI_API_KEY…) sont retirées
pour ces programmes : sinon ils factureraient l'API au lieu d'utiliser l'abonnement.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image

from .config import Reglages
from .i18n import tr, tr_n

# Variables qui feraient basculer les outils sur une facturation à l'usage (API)
CLES_API_CLAUDE = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
CLES_API_CODEX = ("OPENAI_API_KEY", "CODEX_API_KEY")

DELAI_CLAUDE = 15 * 60      # secondes, pour rédiger un scénario
DELAI_IMAGE = 10 * 60       # secondes, par illustration
OPTIONS_CODEX_DEFAUT = "--sandbox workspace-write --skip-git-repo-check"
EXTENSIONS_IMAGES = (".png", ".jpg", ".jpeg", ".webp")

def _aide_connexion_claude() -> str:
    """Aide quand Claude Code n'est pas connecté à l'abonnement."""
    return tr("Claude Code is not logged in to your subscription. Open a terminal, type “claude”, choose the "
              "sign-in with your Claude account (subscription), then type “/exit”. install.bat can also do it "
              "for you.")


def _aide_connexion_codex() -> str:
    """Aide quand Codex n'est pas connecté au compte ChatGPT."""
    return tr("Codex is not logged in to your ChatGPT account. Open a terminal and type “codex login” (a sign-in "
              "page opens in the browser). install.bat can also do it for you.")


class ErreurForfait(RuntimeError):
    """Erreur d'un outil. `bloquante` : inutile de continuer (outil absent, non connecté…)."""

    def __init__(self, message: str, bloquante: bool = False):
        super().__init__(message)
        self.bloquante = bloquante


class Arrete(Exception):
    pass


# ---------------------------------------------------------------------------
# Trouver les programmes
# ---------------------------------------------------------------------------
def _emplacements_connus(nom: str) -> list[Path]:
    """Dossiers où les installateurs officiels déposent les programmes (le PATH d'un raccourci
    peut ne pas encore les connaître juste après l'installation)."""
    maison = Path.home()
    if sys.platform == "win32":
        appdata = Path(os.environ.get("APPDATA") or maison / "AppData" / "Roaming")
        local = Path(os.environ.get("LOCALAPPDATA") or maison / "AppData" / "Local")
        return [maison / ".local" / "bin" / f"{nom}.exe", appdata / "npm" / f"{nom}.cmd",
                local / "Programs" / nom / f"{nom}.exe"]
    return [maison / ".local" / "bin" / nom, maison / ".npm-global" / "bin" / nom, Path("/usr/local/bin") / nom]


EXTENSIONS_WINDOWS = (".exe", ".cmd", ".bat", ".com")


def executable_windows(chemin: str | None, windows: bool | None = None) -> str | None:
    """Sous Windows, npm installe à côté de « codex.cmd » un script « codex » sans extension, prévu
    pour Linux, que Windows ne sait pas lancer (WinError 193) : on prend alors le .exe ou le .cmd."""
    windows = sys.platform == "win32" if windows is None else windows
    if not chemin or not windows:
        return chemin
    p = Path(chemin)
    if p.suffix.lower() in EXTENSIONS_WINDOWS:
        return str(p)
    for ext in EXTENSIONS_WINDOWS:
        voisin = p.with_name(p.name + ext)
        if voisin.is_file():
            return str(voisin)
    return str(p)


def trouver(nom: str, commande: str = "") -> str | None:
    """Chemin du programme `nom` (« claude », « codex ») ; `commande` : chemin imposé dans les réglages."""
    commande = (commande or "").strip().strip('"')
    if commande:
        if Path(commande).is_file():
            return executable_windows(str(Path(commande)))
        return executable_windows(shutil.which(commande))
    if sys.platform == "win32":
        for ext in (".exe", ".cmd"):  # jamais le script sans extension de npm
            trouve = shutil.which(nom + ext)
            if trouve:
                return trouve
    trouve = shutil.which(nom)
    if trouve:
        return executable_windows(trouve)
    return next((str(p) for p in _emplacements_connus(nom) if p.is_file()), None)


def environnement(sans: tuple[str, ...]) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in sans}
    if sys.platform == "win32":
        # Juste après l'installation, le PATH d'un raccourci ignore encore Node.js (nécessaire à codex.cmd)
        chemins = env.get("PATH", "").split(os.pathsep)
        for dossier in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "nodejs",
                        Path(os.environ.get("APPDATA") or Path.home()) / "npm", Path.home() / ".local" / "bin"):
            if dossier.is_dir() and str(dossier) not in chemins:
                chemins.append(str(dossier))
        env["PATH"] = os.pathsep.join(c for c in chemins if c)
    # Les programmes Node.js écrivent en UTF-8 ; on évite toute surprise d'encodage sous Windows
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


@dataclass
class Sortie:
    code: int
    texte: str        # sortie standard
    erreurs: str      # sortie d'erreur


def executer(commande: list[str], entree: str | None = None, dossier: str | Path | None = None,
             env: dict[str, str] | None = None, delai: float = 600, arret: threading.Event | None = None,
             attente: Callable[[float], None] | None = None) -> Sortie:
    """Lance un programme, lui donne `entree` et attend sa fin (arrêt possible à tout moment)."""
    options = {}
    if sys.platform == "win32":
        options["creationflags"] = 0x08000000  # CREATE_NO_WINDOW : pas de console qui clignote
    try:
        proc = subprocess.Popen(commande, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                cwd=str(dossier) if dossier else None, env=env, text=True, encoding="utf-8",
                                errors="replace", **options)
    except OSError as e:
        raise ErreurForfait(tr("Cannot start “{name}”: {error}", name=Path(commande[0]).name, error=e),
                            bloquante=True) from e
    debut = time.monotonic()
    a_envoyer = entree if entree is not None else ""
    while True:
        try:
            sortie, erreurs = proc.communicate(a_envoyer, timeout=0.5)
            break
        except subprocess.TimeoutExpired:
            a_envoyer = None  # l'entrée n'est transmise qu'une fois
            ecoule = time.monotonic() - debut
            if arret is not None and arret.is_set():
                proc.kill()
                proc.communicate()
                raise Arrete() from None
            if ecoule > delai:
                proc.kill()
                proc.communicate()
                minutes = int(delai // 60)
                raise ErreurForfait(tr_n("No answer after {n} minute: giving up.", "No answer after {n} minutes: "
                                          "giving up.", minutes, n=minutes)) from None
            if attente:
                attente(ecoule)
    return Sortie(proc.returncode, sortie or "", erreurs or "")


def _fin(texte: str, lignes: int = 12) -> str:
    morceaux = [l for l in texte.strip().splitlines() if l.strip()]
    return "\n".join(morceaux[-lignes:])


def _probleme_connexion(texte: str) -> bool:
    t = texte.lower()
    return any(m in t for m in ("/login", "not logged in", "not authenticated", "please login", "please log in",
                                "log in again", "invalid api key", "authentication", "unauthorized", "401",
                                "codex login", "sign in"))


def _probleme_limite(texte: str) -> bool:
    t = texte.lower()
    return any(m in t for m in ("usage limit", "rate limit", "limit reached", "quota", "429", "credit balance",
                                "out of credits", "try again later"))


# ---------------------------------------------------------------------------
# Claude Code : rédaction du scénario
# ---------------------------------------------------------------------------
def commande_claude(reglages: Reglages) -> list[str]:
    exe = trouver("claude", reglages.claude_commande)
    if not exe:
        raise ErreurForfait(tr("Claude Code not found. Run install.bat again (it offers to install it), or enter the "
                               "path of claude.exe in the AI and voice settings."), bloquante=True)
    cmd = [exe, "-p", "--output-format", "json"]
    if reglages.claude_modele.strip():
        cmd += ["--model", reglages.claude_modele.strip()]
    return cmd


def lire_reponse_claude(sortie: Sortie) -> str:
    """Texte de la réponse de `claude -p --output-format json` (ou explication de l'échec)."""
    resultat = None
    brut = sortie.texte.strip()
    try:
        donnees = json.loads(brut) if brut else None
    except ValueError:
        donnees = None
    if isinstance(donnees, list):  # mode bavard : liste d'événements, le dernier est le résultat
        donnees = next((d for d in reversed(donnees) if isinstance(d, dict) and d.get("type") == "result"), None)
    if isinstance(donnees, dict):
        resultat = donnees
    tout = f"{sortie.texte}\n{sortie.erreurs}"
    if resultat is not None:
        texte = str(resultat.get("result") or "")
        if not resultat.get("is_error") and resultat.get("subtype", "success") == "success" and texte.strip():
            return texte
        explication = texte or resultat.get("subtype") or tr("unknown error")
        tout = f"{explication}\n{sortie.erreurs}"
    elif sortie.code == 0 and brut:
        return brut  # ancienne version sans JSON : la réponse brute
    if _probleme_connexion(tout):
        raise ErreurForfait(_aide_connexion_claude(), bloquante=True)
    if _probleme_limite(tout):
        raise ErreurForfait(tr("Your Claude subscription usage limit has been reached for now. Try again later.\n\n"
                               "{tail}", tail=_fin(tout, 4)), bloquante=True)
    raise ErreurForfait(tr("Claude Code returned an error:\n\n{detail}",
                           detail=_fin(tout) or tr("code {code}", code=sortie.code)))


def generer_claude(prompt: str, reglages: Reglages, attente: Callable[[float], None] | None = None,
                   arret: threading.Event | None = None, delai: float = DELAI_CLAUDE) -> str:
    """Envoie le prompt du scénario à Claude Code et renvoie sa réponse (le JSON des scènes)."""
    cmd = commande_claude(reglages)
    # Dossier vide : Claude Code n'a aucun fichier de l'utilisateur sous les yeux
    with tempfile.TemporaryDirectory(prefix="whiteboard_claude_") as dossier:
        sortie = executer(cmd, prompt, dossier, environnement(CLES_API_CLAUDE), delai, arret, attente)
    return lire_reponse_claude(sortie)


# ---------------------------------------------------------------------------
# Codex : illustrations avec ChatGPT Images
# ---------------------------------------------------------------------------
def commande_codex(reglages: Reglages, dossier: str | Path) -> list[str]:
    exe = trouver("codex", reglages.codex_commande)
    if not exe:
        raise ErreurForfait(tr("Codex (ChatGPT) not found. Run install.bat again (it offers to install it), or enter "
                               "the path of codex in the AI and voice settings."), bloquante=True)
    options = shlex.split(reglages.codex_options or OPTIONS_CODEX_DEFAUT, posix=True)
    return [exe, "exec", *options, "-C", str(dossier), "-"]


def _images_recentes(dossier: Path, depuis: float) -> list[Path]:
    if not dossier.is_dir():
        return []
    trouvees = []
    for p in dossier.rglob("*"):
        try:
            if p.suffix.lower() in EXTENSIONS_IMAGES and p.is_file() and p.stat().st_mtime >= depuis - 1:
                trouvees.append(p)
        except OSError:
            continue
    return sorted(trouvees, key=lambda p: p.stat().st_mtime, reverse=True)


def _chemins_cites(texte: str) -> list[Path]:
    motif = r"([A-Za-z]:[\\/][^\s\"'<>|*?]+?|/[^\s\"'<>|*?]+?)\.(png|jpe?g|webp)\b"
    return [Path(f"{m.group(1)}.{m.group(2)}") for m in re.finditer(motif, texte, flags=re.I)]


def dossier_codex() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def retrouver_image(cle: str, dossier: Path, texte: str, depuis: float) -> Path | None:
    """L'image que Codex vient de produire : au nom demandé, sinon la plus récente du dossier de
    travail, sinon un chemin cité dans sa réponse, sinon la plus récente de son propre dossier."""
    for ext in EXTENSIONS_IMAGES:
        if (dossier / f"{cle}{ext}").is_file():
            return dossier / f"{cle}{ext}"
    candidats = _images_recentes(dossier, depuis)
    candidats += [p for p in _chemins_cites(texte) if p.is_file() and p.stat().st_mtime >= depuis - 1]
    candidats += _images_recentes(dossier_codex(), depuis)
    for p in candidats:
        try:
            with Image.open(p) as img:
                img.verify()
            return p
        except Exception:  # noqa: BLE001
            continue
    return None


def generer_image_codex(prompt: str, cle: str, dossier: str | Path, reglages: Reglages,
                        attente: Callable[[float], None] | None = None,
                        arret: threading.Event | None = None) -> Path:
    """Fait dessiner une illustration par Codex ; renvoie le fichier « <dossier>/<cle>.png »."""
    dossier = Path(dossier)
    travail = dossier / "_codex" / cle
    if travail.exists():
        shutil.rmtree(travail, ignore_errors=True)
    travail.mkdir(parents=True, exist_ok=True)
    debut = time.time()
    sortie = executer(commande_codex(reglages, travail), prompt, travail, environnement(CLES_API_CODEX),
                      DELAI_IMAGE, arret, attente)
    tout = f"{sortie.texte}\n{sortie.erreurs}"
    image = retrouver_image(cle, travail, tout, debut)
    if image is None:
        if _probleme_connexion(tout):
            raise ErreurForfait(_aide_connexion_codex(), bloquante=True)
        if _probleme_limite(tout):
            raise ErreurForfait(tr("Your ChatGPT subscription usage limit has been reached for now (image generation "
                                   "uses it up quickly). Try again later, or finish with the prompt to "
                                   "copy-paste.\n\n{tail}", tail=_fin(tout, 4)), bloquante=True)
        if "unexpected argument" in tout.lower() or "unrecognized" in tout.lower():
            raise ErreurForfait(tr("Codex rejects the launch options (different version?). Check “Codex options” in "
                                   "the AI and voice settings.\n\n{tail}", tail=_fin(tout, 6)), bloquante=True)
        if tout.strip():
            message = tr("Codex produced no image.\n\nIts answer:\n{answer}", answer=_fin(tout))
        else:
            message = tr("Codex produced no image. (code {code})", code=sortie.code)
        raise ErreurForfait(message)
    final = dossier / f"{cle}.png"
    with Image.open(image) as img:
        img.load()
        (img.convert("RGBA") if "A" in img.getbands() or img.mode == "P" else img.convert("RGB")).save(final)
    shutil.rmtree(travail, ignore_errors=True)
    return final


@dataclass
class Demande:
    cle: str        # nom du fichier attendu (illus_03)
    libelle: str    # pour l'affichage (« scène 4 »)
    prompt: str


def generer_illustrations(demandes: list[Demande], dossier: str | Path, reglages: Reglages,
                          etat: Callable[[str], None] | None = None,
                          arret: threading.Event | None = None) -> tuple[list[Path], list[str]]:
    """Génère les illustrations une à une. Renvoie (images obtenues, problèmes rencontrés).

    Une erreur sur une image n'arrête pas les suivantes, sauf si elle est « bloquante »
    (Codex absent, non connecté, limite atteinte). Un arrêt demandé garde les images déjà faites.
    """
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    images: list[Path] = []
    problemes: list[str] = []
    n = len(demandes)
    for k, d in enumerate(demandes):
        def attente(s, k=k, d=d):
            if etat:
                etat(tr("Image {i} of {n} ({label}) : ChatGPT is drawing… {seconds} s",
                        i=k + 1, n=n, label=d.libelle, seconds=int(s)))
        attente(0)
        try:
            images.append(generer_image_codex(d.prompt, d.cle, dossier, reglages, attente, arret))
        except Arrete:  # les images déjà dessinées sont gardées
            restantes = n - k
            problemes.append(tr_n("Generation stopped: {n} image not drawn.", "Generation stopped: {n} images not "
                                  "drawn.", restantes, n=restantes))
            break
        except ErreurForfait as e:
            problemes.append(tr("{label} ({key}) : {error}", label=d.libelle, key=d.cle, error=e))
            if e.bloquante:
                restantes = n - k - 1
                if restantes:
                    problemes.append(tr_n("{n} following image not attempted.", "{n} following images not attempted.",
                                          restantes, n=restantes))
                break
    shutil.rmtree(dossier / "_codex", ignore_errors=True)
    return images, problemes


# ---------------------------------------------------------------------------
# Vérifications (réglages, install.bat)
# ---------------------------------------------------------------------------
def verifier_claude(reglages: Reglages, essai: bool = True) -> str:
    """Compte rendu en une phrase ; `essai` : envoie une toute petite question pour tester la connexion."""
    exe = trouver("claude", reglages.claude_commande)
    if not exe:
        raise ErreurForfait(tr("Claude Code is not installed."), bloquante=True)
    version = executer([exe, "--version"], env=environnement(CLES_API_CLAUDE), delai=60)
    texte = (version.texte.strip() or version.erreurs.strip()).splitlines()
    nom = texte[0] if texte else tr("unknown version")
    if not essai:
        return tr("Claude Code found ({version}).", version=nom)
    r = Reglages(**{**vars(reglages), "claude_modele": reglages.claude_modele or "haiku"})
    reponse = generer_claude(tr("Reply with only the word OK."), r, delai=180)
    return tr("Claude Code {version} : connected, answer received ({answer}).",
              version=nom, answer=reponse.strip()[:20])


def verifier_codex(reglages: Reglages) -> str:
    exe = trouver("codex", reglages.codex_commande)
    if not exe:
        raise ErreurForfait(tr("Codex is not installed."), bloquante=True)
    env = environnement(CLES_API_CODEX)
    version = executer([exe, "--version"], env=env, delai=60)
    nom = (version.texte.strip() or version.erreurs.strip() or tr("unknown version")).splitlines()[0]
    statut = executer([exe, "login", "status"], env=env, delai=60)
    tout = f"{statut.texte}\n{statut.erreurs}".strip()
    bas = tout.lower()
    if statut.code != 0 or "not logged in" in bas:
        raise ErreurForfait(_aide_connexion_codex(), bloquante=True)
    if "api key" in bas and "chatgpt" not in bas:
        raise ErreurForfait(tr("Codex is logged in with an API key (billed per use), not with your ChatGPT account. "
                               "Type “codex logout” then “codex login” in a terminal."), bloquante=True)
    return tr("{version} : {status}.", version=nom, status=_fin(tout, 1) or tr("connected"))
