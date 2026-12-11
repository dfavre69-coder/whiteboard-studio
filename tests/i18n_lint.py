"""Aides AST pour la conversion i18n : littéraux hors tr()/tr_n(), clés passées à tr()/tr_n().

Utilisé par tests/test_i18n.py et outils/i18n_chaines.py ; jamais par l'application.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import NamedTuple

# Caractères absents de l'anglais (comparaison insensible à la casse : « Étape » est du français aussi).
CARACTERES_NON_ANGLAIS = "àâäçéèêëîïôöùûüœ«»ñáíóú¿¡"
# Caractères du français seul : pour vérifier qu'un texte est bien de l'espagnol (é et ü sont aussi espagnols).
CARACTERES_FRANCAIS_SEULS = "àâçèêëîïôùûœ«»"

# Nombre d'arguments positionnels formant la clé, par fonction de traduction.
_CLES_PAR_FONCTION = {"tr": 1, "tr_n": 2}
# Arguments nommés dont la valeur est toujours un texte affiché.
_MOTS_CLES_INTERFACE = ("text", "label", "title", "message", "detail")
# Boîtes de dialogue de tkinter : titre et message (les deux premiers arguments) sont affichés.
_FONCTIONS_MESSAGEBOX = ("showinfo", "showwarning", "showerror", "askyesno", "askquestion", "askokcancel",
                         "askretrycancel")
# Titre d'une fenêtre posé en positionnel : fenetre.title(…).
_METHODE_TITRE = "title"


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
    ignorees: set[ast.AST] = _arguments_cles(arbre)     # clés de tr()/tr_n(), docstrings, parties de f-strings
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            docstring = _docstring(noeud)
            if docstring is not None:
                ignorees.add(docstring)
        elif isinstance(noeud, ast.JoinedStr):
            ignorees.update(valeur for valeur in noeud.values if isinstance(valeur, ast.Constant))
    trouves: list[tuple[tuple[int, int], Litteral]] = []
    for noeud in ast.walk(arbre):
        if noeud in ignorees:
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
    for argument in _arguments_cles(_analyser(chemin)):
        if _est_chaine(argument) and debut <= argument.lineno <= fin:
            cles.append(((argument.lineno, argument.col_offset), argument.value))
    return [(position[0], cle) for position, cle in sorted(cles, key=lambda cle: cle[0])]


def chaines_ui_hors_tr(chemin: Path, debut: int = 1, fin: int = 10**9) -> list[tuple[int, str]]:
    """(ligne, littéral) des chaînes affichées hors tr() : valeur de text=, label=, title=, message=, detail=
    dans un appel quelconque, titre et message (deux premiers arguments) de messagebox.*, ou titre d'une
    fenêtre passé en positionnel (<fenêtre>.title(…)).

    Ces places doivent porter un appel tr()/tr_n() ou une variable : un mot français sans accent
    (« Titre », « Retirer ») y est invisible pour chaines_hors_tr. Chaîne vide ignorée.
    Une f-string y est toujours signalée (« <f-string> » suivi de ses parties littérales) : l'interpolation
    doit passer par tr("…", **kw). Les arguments nommés de tr()/tr_n() sont des arguments de mise en forme :
    ils ne sont jamais parcourus.
    """
    arbre = _analyser(chemin)
    cles = _arguments_cles(arbre)
    trouves: list[tuple[tuple[int, int], str]] = []
    for appel in ast.walk(arbre):
        if not isinstance(appel, ast.Call):
            continue
        nom = _nom_fonction(appel)
        if nom in _CLES_PAR_FONCTION:
            continue
        candidats = [argument.value for argument in appel.keywords if argument.arg in _MOTS_CLES_INTERFACE]
        if nom in _FONCTIONS_MESSAGEBOX:
            candidats += appel.args[:2]
        elif nom == _METHODE_TITRE and isinstance(appel.func, ast.Attribute):
            candidats += appel.args[:1]
        for candidat in candidats:
            if candidat in cles or not debut <= candidat.lineno <= fin:
                continue
            if isinstance(candidat, ast.JoinedStr):
                litteral = _texte_fstring(candidat)
            elif _est_chaine(candidat) and candidat.value.strip():
                litteral = candidat.value
            else:
                continue
            trouves.append(((candidat.lineno, candidat.col_offset), litteral))
    return [(position[0], litteral) for position, litteral in sorted(trouves, key=lambda trouve: trouve[0])]


def _texte_fstring(noeud: ast.JoinedStr) -> str:
    """« <f-string> » suivi des parties littérales de la f-string, pour reconnaître la chaîne signalée."""
    parties = "".join(valeur.value for valeur in noeud.values if isinstance(valeur, ast.Constant))
    return f"<f-string> {parties}" if parties else "<f-string>"


def _analyser(chemin: Path) -> ast.AST:
    return ast.parse(Path(chemin).read_text(encoding="utf-8"), filename=str(chemin))


def _arguments_cles(arbre: ast.AST) -> set[ast.AST]:
    """Nœuds formant la clé de chaque appel tr()/tr_n() (1er argument ; 1er et 2e pour tr_n)."""
    cles: set[ast.AST] = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Call) and _nom_fonction(noeud) in _CLES_PAR_FONCTION:
            cles.update(noeud.args[:_CLES_PAR_FONCTION[_nom_fonction(noeud)]])
    return cles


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
