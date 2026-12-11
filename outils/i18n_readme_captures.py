"""Captures d'écran des fenêtres de l'interface, pour les README anglais et espagnol.

Pour chaque langue demandée : fenêtre principale, Assistant IA, Illustrations, bibliothèque (icônes et cliparts,
puis personnages), enregistrées sous ``docs/<nom>_<code>.png`` ; puis l'aperçu animé de la démonstration
(``docs/apercu_<code>.gif``). Les liens des README sont mis à jour à la fin.

    uv run python outils/i18n_readme_captures.py                 # en, es
    uv run python outils/i18n_readme_captures.py --langues en

Sous macOS, la capture nécessite le droit « Enregistrement de l'écran » pour l'application qui lance la
commande (Terminal, iTerm…) : sans lui, le script s'arrête avec un message clair — aucune image n'est écrite.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOCS = RACINE / "docs"
PAUSE = 1.2                                   # secondes : laisse le gestionnaire de fenêtres peindre la fenêtre
DECALAGE = (240, 140)                          # position de la fenêtre à l'écran, hors du coin
# nom du fichier README (sans suffixe) → fonction qui ouvre la fenêtre, ou None pour la fenêtre principale
FENETRES = ("interface", "assistant", "illustrations", "icones", "personnages")


def _descendants(widget):
    for enfant in widget.winfo_children():
        yield enfant
        yield from _descendants(enfant)


def capturer(fenetre, chemin: Path) -> bool:
    """Capture d'écran réelle de la fenêtre (PIL.ImageGrab). Échoue clairement si le droit manque."""
    from PIL import ImageGrab
    fenetre.deiconify()
    fenetre.lift()
    fenetre.update()
    for _ in range(100):                                # la fenêtre est affichée avant la capture (5 s au plus)
        if fenetre.winfo_viewable():
            break
        time.sleep(0.05)
        fenetre.update()
    time.sleep(PAUSE)
    # loin du coin de l'écran (indications d'autres applications), mais toujours entièrement visible
    l, h = fenetre.winfo_width(), fenetre.winfo_height()
    ecran_l, ecran_h = fenetre.winfo_screenwidth(), fenetre.winfo_screenheight()
    fenetre.geometry(f"+{max(0, min(DECALAGE[0], ecran_l - l - 8))}+{max(0, min(DECALAGE[1], ecran_h - h - 40))}")
    fenetre.update()
    time.sleep(PAUSE)                                 # la fenêtre se repeine après son déplacement
    fenetre.update()
    x, y = fenetre.winfo_rootx(), fenetre.winfo_rooty()
    l, h = fenetre.winfo_width(), fenetre.winfo_height()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    try:
        image = ImageGrab.grab(bbox=(x, y, x + l, y + h))
        for _ in range(4):                            # fenêtre pas encore peinte (image presque uniforme) : on retente
            gris = image.convert("L")
            if max(gris.getextrema()) - min(gris.getextrema()) > 100:
                break
            time.sleep(1.0)
            fenetre.update()
            image = ImageGrab.grab(bbox=(x, y, x + l, y + h))
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Capture d'écran impossible ({e.__class__.__name__}). Sous macOS, accordez le droit "
                 f"« Enregistrement de l'écran » à l'application qui lance cette commande (Terminal, iTerm…), "
                 f"relancez-la, puis recommencez.")
    image.save(chemin)
    print(f"  {chemin.relative_to(RACINE)} ({l} × {h})")
    return True


def demo_animee(code: str) -> Path:
    """Aperçu animé (GIF 640 × 360, 8 s) de la démonstration dans la langue ``code``."""
    from whiteboard import rendu
    from whiteboard.demo import creer_demo
    from whiteboard.i18n import definir_langue
    from whiteboard.projet import Projet

    definir_langue(code)
    gif = DOCS / f"apercu_{code}.gif"
    with tempfile.TemporaryDirectory() as dossier:
        projet = Projet.charger(creer_demo(Path(dossier) / "demo", langue=code))
        video = Path(dossier) / "demo.mp4"
        rendu.exporter(projet, str(video), echelle=0.5, fichiers_annexes=False)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-t", "8",
                        "-vf", "fps=12,scale=640:-1:flags=lanczos,split[a][b];"
                               "[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer:bayer_scale=4",
                        str(gif)], check=True)
    print(f"  docs/apercu_{code}.gif")
    return gif


def maj_liens_readme(code: str, readme: Path) -> None:
    """Les images du README pointent vers les captures de la langue ``code``."""
    texte = readme.read_text(encoding="utf-8")
    for nom in FENETRES:
        texte = texte.replace(f"docs/{nom}.png", f"docs/{nom}_{code}.png")
    texte = texte.replace("docs/apercu.gif", f"docs/apercu_{code}.gif")
    readme.write_text(texte, encoding="utf-8")
    print(f"  {readme.name} : liens des images mis à jour")


def main() -> int:
    analyse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    analyse.add_argument("--langues", default="en,es", help="langues à capturer, séparées par des virgules")
    args = analyse.parse_args()
    codes = [c.strip() for c in args.langues.split(",") if c.strip()]

    from whiteboard import gui
    from whiteboard.config import Reglages

    for code in codes:
        reglages = Reglages()
        reglages.langue = code
        Reglages.charger = classmethod(lambda cls, chemin=None, r=reglages: r)   # réglages vierges, jamais le fichier réel
        app = gui.Application(langue=code)
        print(code)
        try:
            capturer(app, DOCS / f"interface_{code}.png")
            assistant = gui.AssistantIA(app)
            capturer(assistant, DOCS / f"assistant_{code}.png")
            assistant.destroy()                                   # une seule fenêtre au-dessus à la fois
            illustrations = gui.FenetreIllustrations(app)
            capturer(illustrations, DOCS / f"illustrations_{code}.png")
            illustrations.destroy()
            biblio = gui.SelecteurIcones(app, lambda source: None, genre="clipart")   # onglet demandé, pas le dernier vu
            capturer(biblio, DOCS / f"icones_{code}.png")
            biblio.v_genre.set("personne")
            biblio._changer_genre()
            capturer(biblio, DOCS / f"personnages_{code}.png")
            biblio.destroy()
        finally:
            app.destroy()
        demo_animee(code)
    for code in codes:
        readme = RACINE / {"en": "README.md", "es": "README_es.md", "fr": "README_fr.md"}.get(code, f"README_{code}.md")
        if readme.exists():
            maj_liens_readme(code, readme)
    return 0


if __name__ == "__main__":
    sys.exit(main())
