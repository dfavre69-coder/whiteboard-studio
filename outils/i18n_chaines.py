"""Liste les chaînes à traduire dans un module — outil de développement, jamais utilisé par l'application.

Pour la plage de lignes demandée, affiche :
  (a) « Candidats » : littéraux ayant l'apparence d'un texte affiché à l'utilisateur (heuristique),
      hors tr()/tr_n() — ceux qui restent encore à convertir ;
  (b) « Reste à convertir » : résultat de tests/i18n_lint.chaines_hors_tr(), ce que
      test_pas_de_francais_hors_tr refusera tant que ce n'est ni converti ni listé dans AUTORISES.

L'heuristique (a) ignore les mots seuls sans accent (« Annuler ») : (b) et la relecture restent nécessaires.

Usage :
    uv run python outils/i18n_chaines.py whiteboard/gui.py [--debut N --fin N]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))

from i18n_lint import chaines_hors_tr, contient_non_anglais, litteraux  # noqa: E402  (après le sys.path)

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
    sections = (("Candidats", "texte probablement affiché, hors tr()/tr_n()",
                 candidats(args.module, args.debut, args.fin)),
                ("Reste à convertir", "caractère non anglais hors tr()/tr_n()",
                 chaines_hors_tr(args.module, args.debut, args.fin)))
    print(f"{args.module} — lignes {args.debut} à {fin}")
    for lettre, (titre, detail, entrees) in zip("ab", sections):
        print(f"\n({lettre}) {titre} — {detail} : {len(entrees)}")
        for ligne, texte in entrees:
            print(f"{ligne:>6}: {texte!r}")


if __name__ == "__main__":
    main()
