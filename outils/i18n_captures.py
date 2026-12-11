"""Captures d'écran de l'interface dans les trois langues : vérification visuelle de la traduction.

    uv run python outils/i18n_captures.py                    # en, fr, es → .superpowers/sdd/<date>/screens/
    uv run python outils/i18n_captures.py --langues fr --dossier /tmp/captures

Fenêtre principale, Réglages (IA et voix) et Bibliothèque de visuels, sur des réglages vierges (jamais ceux de
l'utilisateur). macOS : la fenêtre doit être à l'écran, donc deiconify/lift/update puis une pause avant la capture.
Sans PIL.ImageGrab, ou sans droit de capture d'écran (macOS : « could not create image from display »),
repli sur une réplique dessinée : chaque widget à sa place réelle avec son texte (voir dessiner).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

PAUSE = 0.8          # secondes : le temps que le gestionnaire de fenêtres place et dessine la fenêtre
REPLIQUE = False     # --replique : pas de capture d'écran, la réplique dessinée directement


# Classes Python des widgets (type(w).__name__) qui reçoivent un fond : boutons, cases, champs, zones de texte, carnet.
STYLES = {"Button": "#dceafb", "Menubutton": "#dceafb", "Checkbutton": "#f6f6f6", "Radiobutton": "#f6f6f6",
          "Entry": "white", "Combobox": "white", "Spinbox": "white", "Text": "white", "Notebook": "#e6e6e6",
          "Canvas": "white", "Listbox": "white", "LabelFrame": "#f6f6f6"}
AVEC_TEXTE = ("Button", "Menubutton", "Label", "Checkbutton", "Radiobutton", "LabelFrame")


def dessiner(fenetre, chemin: Path) -> bool:
    """Replique de la fenêtre, sans capture d'écran : chaque widget affiché à sa place réelle (géométrie calculée par
    Tk) avec son texte, coupé comme à l'écran quand il n'a pas la place. Pas un rendu pixel à pixel (ni le dessin des
    canevas) mais de quoi voir ce qui déborde, se chevauche ou reste dans une autre langue."""
    from PIL import Image, ImageDraw, ImageFont
    fenetre.update_idletasks()
    l, h = fenetre.winfo_width(), fenetre.winfo_height()
    if l <= 1 or h <= 1:
        print(f"  ! fenêtre non affichée : {chemin.name}", file=sys.stderr)
        return False
    image = Image.new("RGB", (l, h), "#f0f0f0")
    dessin = ImageDraw.Draw(image)
    police = ImageFont.load_default(size=11)
    ox, oy = fenetre.winfo_rootx(), fenetre.winfo_rooty()

    def parcourir(w):
        if w.winfo_viewable():
            x, y, wl, hl = w.winfo_rootx() - ox, w.winfo_rooty() - oy, w.winfo_width(), w.winfo_height()
            classe = type(w).__name__
            texte = w.cget("text") if classe in AVEC_TEXTE else ""
            if classe in ("Combobox", "Entry", "Spinbox"):
                texte = str(w.get())
            elif classe == "Notebook":
                texte = " | ".join(w.tab(t, "text") for t in w.tabs())
            elif classe == "Listbox":
                texte = " / ".join(w.get(0, "end")[:6])
            if classe in STYLES:
                dessin.rectangle([x, y, x + wl - 1, y + hl - 1], fill=STYLES[classe], outline="#8a8a8a")
            for ligne in (texte.replace("\r", "").split("\n") if texte else []):   # un libellé peut avoir des lignes
                if wl <= 8 or hl <= 8:
                    continue
                while ligne and dessin.textlength(ligne, font=police) > wl - 6:
                    ligne = ligne[:-1]
                dessin.text((x + 3, y + max(1, (hl - 13) // 2)), ligne, fill="black", font=police)
                y += 14
        for enfant in w.winfo_children():
            parcourir(enfant)

    parcourir(fenetre)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    image.save(chemin)
    print(f"  {chemin.name} ({l} × {h}, réplique)")
    return True


def _descendants(widget):
    for enfant in widget.winfo_children():
        yield enfant
        yield from _descendants(enfant)


def capturer(fenetre, chemin: Path) -> bool:
    """Capture l'écran occupé par la fenêtre (ImageGrab, qui appelle `screencapture` sur macOS) ; sans droit de
    capture d'écran, repli sur la réplique dessinée (dessiner)."""
    if REPLIQUE:
        return dessiner(fenetre, chemin)
    try:
        from PIL import ImageGrab
    except ImportError:  # pragma: no cover
        print("  ! PIL.ImageGrab indisponible : réplique dessinée", file=sys.stderr)
        return dessiner(fenetre, chemin)
    fenetre.deiconify()
    fenetre.lift()
    fenetre.update()
    time.sleep(PAUSE)
    fenetre.update()
    x, y = fenetre.winfo_rootx(), fenetre.winfo_rooty()
    l, h = fenetre.winfo_width(), fenetre.winfo_height()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    try:
        ImageGrab.grab(bbox=(x, y, x + l, y + h)).save(chemin)
    except Exception as e:  # noqa: BLE001  (macOS sans droit de « capture d'écran », pas d'affichage…)
        print(f"  ! capture impossible ({e.__class__.__name__}) : réplique dessinée", file=sys.stderr)
        return dessiner(fenetre, chemin)
    print(f"  {chemin.name} ({l} × {h})")
    return True


def main() -> int:
    analyse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    analyse.add_argument("--langues", default="en,fr,es", help="langues à capturer, séparées par des virgules")
    analyse.add_argument("--dossier", type=Path, default=None, help="dossier des PNG (défaut : .superpowers/sdd/*/screens/)")
    analyse.add_argument("--replique", action="store_true", help="pas de capture d'écran : la réplique dessinée seulement")
    args = analyse.parse_args()
    global REPLIQUE
    REPLIQUE = args.replique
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
            reglages_fen = gui.FenetreReglages(app)
            ouverts.append(reglages_fen)
            for carnet in (w for w in _descendants(reglages_fen) if isinstance(w, gui.ttk.Notebook)):
                for i, onglet in enumerate(carnet.tabs()):        # une capture par page des Réglages
                    carnet.select(onglet)
                    nom = "settings" if i == 0 else f"settings-{i + 1}"
                    prises += capturer(reglages_fen, dossier / f"{code}-{nom}.png")
            biblio = gui.SelecteurIcones(app, lambda source: None)
            ouverts.append(biblio)
            prises += capturer(biblio, dossier / f"{code}-library.png")
            biblio.v_genre.set("personne")                          # onglet des personnages (commande du bouton radio)
            biblio._changer_genre()
            prises += capturer(biblio, dossier / f"{code}-library-persona.png")
        finally:
            for fenetre in ouverts:
                fenetre.destroy()
            app.destroy()
    print(f"{prises} capture(s) dans {dossier}")
    return 0 if prises else 1


if __name__ == "__main__":
    sys.exit(main())
