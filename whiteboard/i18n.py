"""Internationalisation de l'interface : l'anglais est la langue source, le français et l'espagnol sont traduits.

Tout texte affiché s'écrit en anglais dans le code et passe par tr() — tr_n() pour les pluriels.
La clé de recherche est ce texte anglais lui-même ; la traduction vient des catalogues
``locales/<code>/<module>.json``. Une clé absente retombe sur l'anglais : rien ne plante, jamais.

Les textes que l'application écrit dans un projet ou une vidéo (échantillons de scènes, fin de vidéo,
fiche de publication) suivent la langue du projet, pas celle de l'interface : le rendu les produit
sous le contexte langue_contenu(). Aucune dépendance externe.
"""
from __future__ import annotations

import contextlib
import json
import locale
import os
import re
import sys
from contextlib import AbstractContextManager
from contextvars import ContextVar
from pathlib import Path

LANGUES: dict[str, str] = {"en": "English", "fr": "Français", "es": "Español"}   # nom affiché, dans sa propre langue
CODE_PAR_DEFAUT = "en"
DOSSIER_LOCALES: Path = Path(__file__).parent / "locales"
# Noms de locale de Windows, où LANG et LC_* ne sont pas renseignés (« French_France.1252 » → « fr »).
NOMS_LANGUE: dict[str, str] = {"french": "fr", "france": "fr", "spanish": "es", "spain": "es", "english": "en"}
# Identifiants de langue primaire Windows (GetUserDefaultUILanguage() & 0x3FF) → langue gérée.
LANGUES_WINDOWS: dict[int, str] = {0x0C: "fr", 0x0A: "es", 0x09: "en"}

_langue_base: str = CODE_PAR_DEFAUT                       # langue de l'interface, posée par definir_langue()
_catalogues: dict[str, dict[str, str]] = {}               # catalogues fusionnés, par langue
_contexte_langue: ContextVar[str | None] = ContextVar("i18n_langue_contenu", default=None)


def normaliser(code: str | None) -> str:
    """Ramène un code de locale à une langue gérée : « fr_FR », « es-ES », « FR » → « fr », « es », « fr ».

    Code inconnu, vide ou None → CODE_PAR_DEFAUT.
    """
    racine = _racine(code)
    return racine if racine in LANGUES else CODE_PAR_DEFAUT


def _racine(code: str | None) -> str:
    """Partie linguistique d'un nom de locale (« fr_FR.UTF-8 » → « fr », « French_France.1252 » → « french ») ;
    vide si absente."""
    if not isinstance(code, str):
        return ""
    return re.split(r"[_\-.]", code.strip().lower(), maxsplit=1)[0]


def _langue_du_nom(nom: str | None) -> str | None:
    """Langue gérée désignée par un nom de locale, sinon None.

    Accepte les codes ISO (« fr_FR.UTF-8 », « es-ES ») et les noms de locale Windows
    (« French_France.1252 », « Spanish_Spain », « English_United States »).
    """
    racine = _racine(nom)
    return racine if racine in LANGUES else NOMS_LANGUE.get(racine)


def langue_systeme() -> str:
    """Langue du système, pour un utilisateur qui n'a rien réglé ; ne lève jamais d'exception.

    Première variable renseignée et non vide parmi LC_ALL, LC_MESSAGES, LANG : elle fait foi (priorité POSIX).
    Si elle désigne une langue gérée, c'est celle-ci ; sinon (C, POSIX, pt_BR…) c'est CODE_PAR_DEFAUT.
    Quand aucune ne l'est : locale.getlocale(), puis sous Windows la langue de l'interface système.
    """
    for nom in ("LC_ALL", "LC_MESSAGES", "LANG"):
        valeur = os.environ.get(nom)
        if valeur:
            return _langue_du_nom(valeur) or CODE_PAR_DEFAUT
    try:
        nom_locale = locale.getlocale()[0]
    except (ValueError, TypeError):
        nom_locale = None             # locale illisible (environnement minimal, CI) : on passe à la suite
    langue = _langue_du_nom(nom_locale)
    if langue is not None:
        return langue
    if sys.platform == "win32":
        return _langue_windows()
    return CODE_PAR_DEFAUT


def _langue_windows() -> str:
    """Langue de l'interface Windows, dernier recours de langue_systeme() ; CODE_PAR_DEFAUT si inaccessible.

    ctypes n'est importé qu'ici : les autres plateformes n'y touchent jamais.
    """
    try:
        import ctypes
        lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except (ImportError, AttributeError, OSError):
        return CODE_PAR_DEFAUT
    return LANGUES_WINDOWS.get(lcid & 0x3FF, CODE_PAR_DEFAUT)


def langue_courante() -> str:
    """Langue en service : celle du contexte langue_contenu() ouvert, sinon la langue de l'interface."""
    return _contexte_langue.get() or _langue_base


def definir_langue(code: str) -> str:
    """Pose la langue de l'interface (normalisée), vide le cache des catalogues ; renvoie le code appliqué.

    À appeler au démarrage — et dans les tests — jamais pendant que l'interface tourne.
    """
    global _langue_base
    _langue_base = normaliser(code)
    _catalogues.clear()
    return _langue_base


def resoudre_langue(pref: str | None) -> str:
    """Langue à appliquer pour un réglage donné : vide, blanc ou None → celle du système, sinon le réglage (normalisé)."""
    if not (pref or "").strip():
        return langue_systeme()
    return normaliser(pref)


def catalogue(code: str) -> dict[str, str]:
    """Catalogue d'une langue : fusion des ``<code>/*.json`` (par ordre de nom de fichier), mise en cache
    par langue (cache vidé par definir_langue). Dossier absent → {}. Ne pas modifier le dictionnaire renvoyé.
    Un fichier illisible est sauté, avec une ligne sur stderr : le reste du catalogue reste disponible.
    """
    code = normaliser(code)
    if code not in _catalogues:
        fusion: dict[str, str] = {}
        for chemin in sorted((DOSSIER_LOCALES / code).glob("*.json")):
            try:
                donnees = json.loads(chemin.read_text(encoding="utf-8"))
                if not isinstance(donnees, dict):
                    raise ValueError("catalogue sans objet")
                fusion.update(donnees)
            except (OSError, ValueError):       # ValueError : JSON mal formé, encodage invalide ou fichier sans objet
                print(f"Catalogue illisible : {chemin}", file=sys.stderr)
        _catalogues[code] = fusion
    return _catalogues[code]


def tr(texte: str, langue: str | None = None, /, **kwargs) -> str:
    """Traduit un texte anglais : la valeur du catalogue de la langue, sinon le texte lui-même ;
    puis ``.format(**kwargs)`` — seulement si des arguments nommés sont donnés.

    `texte` et `langue` sont positionnels uniquement, pour laisser ces noms aux placeholders :
    tr("Hello", "fr"), tr("Écrit : {texte}", texte=…).
    """
    code = normaliser(langue) if langue else langue_courante()
    sortie = catalogue(code).get(texte, texte)
    return sortie.format(**kwargs) if kwargs else sortie


def tr_n(singulier: str, pluriel: str, n: int, langue: str | None = None, /, **kwargs) -> str:
    """Traduit selon un nombre : pluriel si n > 1 en français (« 0 scène »), si n ≠ 1 dans les autres langues.

    n et langue sont positionnels uniquement, pour pouvoir les passer aussi à la mise en forme
    ou les utiliser comme placeholder : tr_n("{n} scene", "{n} scenes", n, "fr", n=n).
    """
    code = normaliser(langue) if langue else langue_courante()
    pluriel_si = n > 1 if code == "fr" else n != 1
    return tr(pluriel if pluriel_si else singulier, code, **kwargs)


@contextlib.contextmanager
def langue_contenu(code: str) -> AbstractContextManager[str]:
    """Ouvre un contexte où les textes suivent une autre langue que l'interface (celle du projet ouvert) ;
    la langue antérieure est rétablie en sortie, même sur exception. Rend la langue appliquée.

    C'est une variable de contexte : elle ne traverse pas les threads créés à l'intérieur.
    """
    appliquee = normaliser(code)
    jeton = _contexte_langue.set(appliquee)
    try:
        yield appliquee
    finally:
        _contexte_langue.reset(jeton)
