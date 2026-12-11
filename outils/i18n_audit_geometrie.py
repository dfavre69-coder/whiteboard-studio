"""Audit géométrique de l'interface (métriques réelles de Tk) : widgets rognés ou hors de leur fenêtre, par langue.

    uv run python outils/i18n_audit_geometrie.py

Ouvre la fenêtre principale, l'Assistant IA, les Réglages (chaque page) et la Bibliothèque (cliparts, personnages)
en en, fr et es, sur des réglages vierges, et liste ce qui n'a pas la largeur ou la hauteur demandée, ou ce qui
dépasse du bas ou de la droite de la fenêtre. Les fenêtres s'affichent un instant.
"""
import sys
import tkinter as tk
from tkinter import ttk
from whiteboard import gui
from whiteboard.config import Reglages

TEXTES = (ttk.Label, ttk.Button, ttk.Checkbutton, ttk.Radiobutton, ttk.Combobox, ttk.Menubutton)

def descendants(w):
    for e in w.winfo_children():
        yield e
        yield from descendants(e)

def audit(fen, nom, code, out):
    fen.update()
    bx, by = fen.winfo_rootx(), fen.winfo_rooty()
    bord_droit, bas = bx + fen.winfo_width(), by + fen.winfo_height()
    for w in descendants(fen):
        if isinstance(w, ttk.Notebook):
            continue
        if not w.winfo_ismapped():
            continue
        wx, wy = w.winfo_rootx(), w.winfo_rooty()
        probleme = []
        if isinstance(w, TEXTES) and w.winfo_width() < w.winfo_reqwidth():
            probleme.append(f"largeur {w.winfo_width()} < {w.winfo_reqwidth()}")
        if isinstance(w, TEXTES) and w.winfo_height() < w.winfo_reqheight():
            probleme.append(f"hauteur {w.winfo_height()} < {w.winfo_reqheight()}")
        if wx + w.winfo_width() > bord_droit + 1 or wy + w.winfo_height() > bas + 1:
            probleme.append("hors fenêtre (bas/droite)")
        if probleme:
            texte = w.cget("text") if "text" in w.keys() else (str(w.get())[:40] if isinstance(w, ttk.Combobox) else "")
            out.append(f"  {code} {nom}: {type(w).__name__} « {str(texte)[:60]} » : {' ; '.join(probleme)}")

for code in ("en", "fr", "es"):
    r = Reglages(); r.langue = code
    Reglages.charger = classmethod(lambda cls, chemin=None, r=r: r)
    app = gui.Application(langue=code)
    app.deiconify(); app.update()
    out = []
    audit(app, "main", code, out)
    f = gui.FenetreReglages(app); f.deiconify()
    for t in (w for w in descendants(f) if isinstance(w, ttk.Notebook)):
        for i, onglet in enumerate(t.tabs()):
            t.select(onglet)
            audit(f, f"settings-{i + 1}", code, out)
    f.destroy()
    b = gui.SelecteurIcones(app, lambda s: None); b.deiconify()
    audit(b, "library", code, out)
    b.v_genre.set("personne"); b._changer_genre()
    audit(b, "library-persona", code, out)
    b.destroy()
    a = gui.AssistantIA(app); a.deiconify()
    audit(a, "assistant", code, out)
    print(f"{code}: fenêtre principale {app.winfo_width()} × {app.winfo_height()}")
    a.destroy()
    print("\n".join(out) or f"  rien de rogné ni hors fenêtre ({code})")
    app.destroy()
