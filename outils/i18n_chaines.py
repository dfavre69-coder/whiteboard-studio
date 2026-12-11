"""Liste les chaînes à traduire dans un module — outil de développement, jamais utilisé par l'application.

Pour la plage de lignes demandée, affiche :
  (a) « Candidats » : littéraux ayant l'apparence d'un texte affiché à l'utilisateur (heuristique),
      hors tr()/tr_n() — ceux qui restent encore à convertir ;
  (b) « Reste à convertir », ce que refuseront les tests de tests/test_i18n.py tant que ce n'est pas converti :
      · caractère non anglais hors tr()/tr_n() (tests/i18n_lint.chaines_hors_tr, « français hors tr() ») ;
      · « Interface hors tr() » : littéral en text=, label=, title=, message=, detail= ou dans messagebox.*
        (chaines_ui_hors_tr, « texte d'interface hors tr() »).

L'heuristique (a) ignore les mots seuls sans accent (« Annuler ») : la seconde liste de (b) les rattrape aux
places d'interface ; ailleurs, la relecture reste nécessaire.

Usage :
    uv run python outils/i18n_chaines.py whiteboard/gui.py [--debut N --fin N]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))

from i18n_lint import chaines_hors_tr, chaines_ui_hors_tr, contient_non_anglais, litteraux  # noqa: E402  (après le sys.path)

PONCTUATION_FIN = (".", "!", "?", ":", "…")
FIN_PAR_DEFAUT = 10**9


def candidats(chemin: Path, debut: int = 1, fin: int = FIN_PAR_DEFAUT) -> list[tuple[int, str]]:
    """Littéraux d'apparence « texte affiché » : contient une espace et au moins 3 minuscules,
    ou un caractère non anglais, ou se termine par une ponctuation de phrase.
    """
    resultats = []
    for litteral in litteraux(chemin, debut, fin):
        texte = litteral.texte
        if (contient_non_anglais(texte) or texte.rstrip().endswith(PONCTUATION_FIN)
                or (" " in texte and sum(caractere.islower() for caractere in texte) >= 3)):
            resultats.append((litteral.ligne, texte))
    return resultats


def _imprimer(entrees: list[tuple[int, str]], marge: str = "   ") -> None:
    for ligne, texte in entrees:
        print(f"{marge}{ligne:>6}: {texte!r}")


def main(argv: list[str] | None = None) -> None:
    analyseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("module", type=Path, help="fichier Python à parcourir (ex. whiteboard/gui.py)")
    analyseur.add_argument("--debut", type=int, default=1, help="première ligne prise en compte (défaut : 1)")
    analyseur.add_argument("--fin", type=int, default=FIN_PAR_DEFAUT,
                           help="dernière ligne prise en compte (défaut : la fin du fichier)")
    args = analyseur.parse_args(argv)
    if not args.module.is_file():
        analyseur.error(f"fichier introuvable : {args.module}")
    fin = "la fin" if args.fin >= FIN_PAR_DEFAUT else str(args.fin)
    chemin, debut, fin_ligne = args.module, args.debut, args.fin
    print(f"{chemin} — lignes {debut} à {fin}")
    candidats_ = candidats(chemin, debut, fin_ligne)
    print(f"\n(a) Candidats — texte probablement affiché, hors tr()/tr_n() : {len(candidats_)}")
    _imprimer(candidats_)
    print("\n(b) Reste à convertir")
    for titre, entrees in (("caractère non anglais hors tr()/tr_n()", chaines_hors_tr(chemin, debut, fin_ligne)),
                           ("Interface hors tr() — text=, label=, title=, message=, detail=, messagebox.*",
                            chaines_ui_hors_tr(chemin, debut, fin_ligne))):
        print(f"    {titre} : {len(entrees)}")
        _imprimer(entrees, marge="      ")


if __name__ == "__main__":
    main()
