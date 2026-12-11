"""Aides AST pour la conversion i18n : littéraux hors tr()/tr_n(), clés passées à tr()/tr_n().

Utilisé par tests/test_i18n.py et outils/i18n_chaines.py ; jamais par l'application.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import NamedTuple

# Caractères absents de l'anglais (comparaison insensible à la casse : « Étape » est du français aussi).
CARACTERES_NON_ANGLAIS = "àâäçéèêëîïôöùûüœ«»ñáíóú¿¡"

# Nombre d'arguments positionnels formant la clé, par fonction de traduction.
_CLES_PAR_FONCTION = {"tr": 1, "tr_n": 2}


class Litteral(NamedTuple):
    """Chaîne du code source, hors docstrings et hors clés de tr()/tr_n()."""
    ligne: int
    texte: str           # texte complet ; « {} » remplace chaque expression d'une f-string
    parties: list[str]   # parties littérales : une seule pour une chaîne simple, plusieurs pour une f-string


def contient_non_anglais(texte: str) -> bool:
    """Vrai dès que le texte contient un caractère non anglais, majuscules accentuées comprises (« É », « À »)."""
    return any(caractere in CARACTERES_NON_ANGLAIS for caractere in texte.lower())


def litteraux(chemin: Path, debut: int = 1, fin: int = 10**9) -> list[Litteral]:
    """Chaînes (constantes et f-strings) commençant entre les lignes debut et fin, dans l'ordre du source."""
    arbre = _analyser(chemin)
    ignorees: set[int] = set()     # id() des nœuds traités à part : docstrings, clés de tr()/tr_n(), parties de f-strings
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            docstring = _docstring(noeud)
            if docstring is not None:
                ignorees.add(id(docstring))
        elif isinstance(noeud, ast.JoinedStr):
            ignorees.update(id(valeur) for valeur in noeud.values if isinstance(valeur, ast.Constant))
        elif isinstance(noeud, ast.Call):
            nom = _nom_fonction(noeud)
            if nom in _CLES_PAR_FONCTION:
                ignorees.update(id(argument) for argument in noeud.args[:_CLES_PAR_FONCTION[nom]])
    trouves: list[tuple[tuple[int, int], Litteral]] = []
    for noeud in ast.walk(arbre):
        if id(noeud) in ignorees:
            continue
        if isinstance(noeud, ast.JoinedStr) and debut <= noeud.lineno <= fin:
            parties = [valeur.value for valeur in noeud.values if isinstance(valeur, ast.Constant)]
            texte = "".join(partie.value if isinstance(partie, ast.Constant) else "{}" for partie in noeud.values)
            trouves.append(((noeud.lineno, noeud.col_offset), Litteral(noeud.lineno, texte, parties)))
        elif isinstance(noeud, ast.Constant) and isinstance(noeud.value, str) and debut <= noeud.lineno <= fin:
            texte = noeud.value
            trouves.append(((noeud.lineno, noeud.col_offset), Litteral(noeud.lineno, texte, [texte])))
    return [litteral for _, litteral in sorted(trouves, key=lambda trouve: trouve[0])]


def chaines_hors_tr(chemin: Path, debut: int = 1, fin: int = 10**9) -> list[tuple[int, str]]:
    """(ligne, littéral) des constantes et des parties littérales de f-strings contenant un caractère non anglais,
    hors docstrings et hors clés de tr()/tr_n(). Une f-string est signalée à sa propre ligne.
    """
    return [(litteral.ligne, partie)
            for litteral in litteraux(chemin, debut, fin)
            for partie in litteral.parties
            if contient_non_anglais(partie)]


def cles_tr(chemin: Path, debut: int = 1, fin: int = 10**9) -> list[tuple[int, str]]:
    """(ligne, clé) des clés littérales passées à tr() (1er argument) et à tr_n() (1er et 2e arguments)."""
    cles: list[tuple[tuple[int, int], str]] = []
    for noeud in ast.walk(_analyser(chemin)):
        if not isinstance(noeud, ast.Call):
            continue
        nom = _nom_fonction(noeud)
        if nom in _CLES_PAR_FONCTION:
            for argument in noeud.args[:_CLES_PAR_FONCTION[nom]]:
                if _est_chaine(argument) and debut <= argument.lineno <= fin:
                    cles.append(((argument.lineno, argument.col_offset), argument.value))
    return [(position[0], cle) for position, cle in sorted(cles, key=lambda cle: cle[0])]


def _analyser(chemin: Path) -> ast.AST:
    return ast.parse(Path(chemin).read_text(encoding="utf-8"), filename=str(chemin))


def _est_chaine(noeud: ast.AST) -> bool:
    return isinstance(noeud, ast.Constant) and isinstance(noeud.value, str)


def _docstring(noeud: ast.AST) -> ast.Constant | None:
    """Nœud de la docstring d'un module, d'une classe ou d'une fonction, s'il y en a une."""
    premier = noeud.body[0] if noeud.body else None
    if isinstance(premier, ast.Expr) and _est_chaine(premier.value):
        return premier.value
    return None


def _nom_fonction(appel: ast.Call) -> str | None:
    """Nom de la fonction appelée, pour tr(…) comme pour i18n.tr(…) ; None pour toute autre forme."""
    fonction = appel.func
    if isinstance(fonction, ast.Name):
        return fonction.id
    if isinstance(fonction, ast.Attribute):
        return fonction.attr
    return None
