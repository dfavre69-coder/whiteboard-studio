"""Captures d'écran de l'interface dans les trois langues : vérification visuelle de la traduction.

    uv run python outils/i18n_captures.py                    # en, fr, es → .superpowers/sdd/<date>/screens/
    uv run python outils/i18n_captures.py --langues fr --dossier /tmp/captures

Fenêtre principale, Réglages (IA et voix) et Bibliothèque de visuels, sur des réglages vierges (jamais ceux de
l'utilisateur). macOS : la fenêtre doit être à l'écran, donc deiconify/lift/update puis une pause avant la capture.
Sans PIL.ImageGrab, la capture est annoncée manquante (le script ne s'arrête pas).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

PAUSE = 0.8          # secondes : le temps que le gestionnaire de fenêtres place et dessine la fenêtre


def capturer(fenetre, chemin: Path) -> bool:
    """Capture la partie de l'écran occupée par la fenêtre ; False si la capture est impossible."""
    try:
        from PIL import ImageGrab
    except ImportError:  # pragma: no cover
        print("  ! PIL.ImageGrab indisponible", file=sys.stderr)
        return False
    fenetre.deiconify()
    fenetre.lift()
    fenetre.update()
    time.sleep(PAUSE)
    fenetre.update()
    x, y = fenetre.winfo_rootx(), fenetre.winfo_rooty()
    l, h = fenetre.winfo_width(), fenetre.winfo_height()
    if l <= 1 or h <= 1:
        print(f"  ! fenêtre non affichée : {chemin.name}", file=sys.stderr)
        return False
    chemin.parent.mkdir(parents=True, exist_ok=True)
    ImageGrab.grab(bbox=(x, y, x + l, y + h)).save(chemin)
    print(f"  {chemin.name} ({l} × {h})")
    return True


def main() -> int:
    analyse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    analyse.add_argument("--langues", default="en,fr,es", help="langues à capturer, séparées par des virgules")
    analyse.add_argument("--dossier", type=Path, default=None, help="dossier des PNG (défaut : .superpowers/sdd/*/screens/)")
    args = analyse.parse_args()
    from whiteboard import gui
    from whiteboard.config import Reglages

    dossier = args.dossier or Path(__file__).resolve().parent.parent / ".superpowers" / "sdd" / "2026-12-11-i18n" / "screens"
    prises = 0
    for code in args.langues.split(","):
        reglages = Reglages()
        reglages.langue = code
        Reglages.charger = classmethod(lambda cls, chemin=None, r=reglages: r)     # réglages vierges, jamais le fichier réel
        app = gui.Application(langue=code)
        print(code)
        ouverts = []
        try:
            prises += capturer(app, dossier / f"{code}-main.png")
            for nom, fabrique in (("settings", lambda: gui.FenetreReglages(app)),
                                  ("library", lambda: gui.SelecteurIcones(app, lambda source: None))):
                fenetre = fabrique()
                ouverts.append(fenetre)
                prises += capturer(fenetre, dossier / f"{code}-{nom}.png")
        finally:
            for fenetre in ouverts:
                fenetre.destroy()
            app.destroy()
    print(f"{prises} capture(s) dans {dossier}")
    return 0 if prises else 1


if __name__ == "__main__":
    sys.exit(main())
