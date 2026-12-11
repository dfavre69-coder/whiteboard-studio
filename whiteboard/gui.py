"""Interface graphique (Tkinter)."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from copy import deepcopy
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from PIL import ImageTk

from . import __version__, i18n
from .config import LANGUES_TTS, MODELES_TTS, Reglages
from .i18n import tr, tr_n
from .modeles import MODELES, scene_exemple
from . import modeles
from .projet import Projet, Scene, depuis_plan_texte
from .vecteur import (PREFIXE_CLIPART, PREFIXE_ICONE, categories_cliparts, categories_icones, chercher_cliparts,
                      chercher_icones, vignette_clipart, vignette_icone)

TITRE_APP = "Whiteboard Studio"
# Libellés affichés : l'anglais est la source et tr() les traduit ; les codes, motifs et tailles (valeurs internes,
# persistées dans les projets) ne changent jamais. Listes déroulantes : _cle() et _valeur() font l'aller-retour.
TYPES_IMAGE = [("Images and vector drawings", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.svg"),
               ("Vector drawings (SVG)", "*.svg"), ("All files", "*.*")]
TYPES_AUDIO = [("Audio", "*.wav *.mp3 *.m4a *.ogg *.flac *.aac"), ("All files", "*.*")]
TYPES_PROJET = [("Whiteboard project", "*.json")]
MAINS = {"Right hand": "droite", "Left hand": "gauche"}     # main qui tient le stylo (ou chemin d'un PNG)
MODES = {"Drawing then colors": "couleur", "Line drawing only": "trait"}
TRANSITIONS = {"Slide left": "glisser", "Crossfade": "fondu", "Straight cut": "coupe"}
RYTHMES = {"Normal (long video)": "normal", "Short (fast-paced, no dead time)": "short"}
SOUS_TITRES = {"None": "", "Simple (word groups)": "simple", "Karaoke (colored word)": "karaoke"}


def libelle_dessin(moteur: str) -> str:
    return tr("Draw with ComfyUI (local)") if moteur == "comfyui" else tr("Draw with ChatGPT (subscription)")


def choix_moteur(parent, app, rappel=None) -> ttk.Checkbutton:
    """Case « Utiliser ComfyUI (local) » : décochée, c'est ChatGPT comme avant. Enregistrée dans les réglages."""
    v = tk.BooleanVar(value=app.reglages.moteur_images == "comfyui")

    def change():
        app.reglages.moteur_images = "comfyui" if v.get() else "chatgpt"
        app.reglages.enregistrer()
        if rappel:
            rappel(app.reglages.moteur_images)
    case = ttk.Checkbutton(parent, text=tr("Use ComfyUI (local)"), variable=v, command=change)
    case.variable = v  # garde la variable en vie avec la case
    return case


FORMATS = {"1920 × 1080 (YouTube, Full HD)": (1920, 1080), "1280 × 720 (HD)": (1280, 720),
           "3840 × 2160 (4K)": (3840, 2160), "1080 × 1920 (Shorts, vertical)": (1080, 1920),
           "1080 × 1080 (square)": (1080, 1080)}


def ouvrir_fichier(chemin: str) -> None:
    if sys.platform == "win32":
        os.startfile(chemin)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", chemin])
    else:
        subprocess.Popen(["xdg-open", chemin])


def _cle(dico: dict, valeur):
    """Libellé traduit correspondant à une valeur interne ; à défaut, celui de la première entrée."""
    for k, v in dico.items():
        if v == valeur:
            return tr(k)
    return tr(next(iter(dico)))


def _valeur(dico: dict, libelle: str, defaut=None):
    """Valeur interne du libellé traduit affiché dans une liste déroulante ; defaut si le texte n'en est pas un
    (format libre « 1000 × 500 »)."""
    for k, v in dico.items():
        if tr(k) == libelle:
            return v
    return defaut


class Application(tk.Tk):
    def __init__(self, chemin_projet: str | None = None, langue: str | None = None):
        super().__init__()
        self.title(TITRE_APP)
        self.geometry("1320x900")
        self.minsize(1100, 780)
        self.style = ttk.Style(self)
        if "vista" in self.style.theme_names():
            self.style.theme_use("vista")
        elif "clam" in self.style.theme_names():
            self.style.theme_use("clam")
        self.style.configure("Titre.TLabel", font=("Segoe UI", 11, "bold"))
        self.style.configure("Grand.TButton", padding=(14, 6))

        self.reglages = Reglages.charger()
        # `langue` (option --lang de la CLI) l'emporte sur le réglage ; sinon le réglage, sinon le système
        i18n.definir_langue(i18n.resoudre_langue(langue or self.reglages.langue))   # avant tout texte affiché
        self.projet = Projet(scenes=[Scene(titre=tr("My first scene"))], langue=i18n.langue_courante())
        self.chemin: Path | None = None
        self.modifie = False
        self.index = 0
        self._chargement = False
        self._apercu_img = None
        self._apercu_job = None
        self._apercu_gen = 0
        self._file: queue.Queue = queue.Queue()
        self._arret: threading.Event | None = None
        self._arret_illus: threading.Event | None = None
        self._auto: list[str] | None = None     # étapes restantes du pilote automatique
        self._auto_bilan: list[str] = []
        self._auto_debut = 0.0

        self._construire()
        try:
            from PIL import Image
            icone = Path(__file__).parent / "assets" / "icone.png"
            self._icone = ImageTk.PhotoImage(Image.open(icone))
            self.iconphoto(True, self._icone)
        except Exception:  # noqa: BLE001
            pass
        self.protocol("WM_DELETE_WINDOW", self._quitter)
        self.bind_all("<Control-s>", lambda e: self.enregistrer())
        self.bind_all("<Control-o>", lambda e: self.ouvrir())
        self.bind_all("<Control-n>", lambda e: self.nouveau())
        if chemin_projet:
            self._charger(Path(chemin_projet))
        else:
            self._rafraichir_tout()
        self.after(100, self._lire_file)

    # ------------------------------------------------------------------ UI
    def _construire(self) -> None:
        barre = ttk.Frame(self, padding=(8, 6))
        barre.pack(fill="x")
        for texte, cmd in [(tr("New"), self.nouveau), (tr("Open…"), self.ouvrir),
                           (tr("Save"), self.enregistrer), (tr("Save as…"), self.enregistrer_sous),
                           (tr("Text plan…"), self.importer_plan),
                           (tr("AI assistant…"), self.assistant_ia),
                           (tr("AI and voice settings…"), self.ouvrir_reglages),
                           (tr("Demo"), self.demo)]:
            ttk.Button(barre, text=texte, command=cmd).pack(side="left", padx=2)
        self.bouton_export = ttk.Button(barre, text=tr("Export the video…"), style="Grand.TButton",
                                        command=self.exporter)
        self.bouton_export.pack(side="right", padx=2)
        self.bouton_apercu = ttk.Button(barre, text=tr("Animated preview"), command=self.apercu_anime)
        self.bouton_apercu.pack(side="right", padx=6)

        corps = ttk.PanedWindow(self, orient="horizontal")
        corps.pack(fill="both", expand=True, padx=8, pady=(0, 4))

        # --- liste des scènes ------------------------------------------
        gauche = ttk.Frame(corps, padding=4)
        corps.add(gauche, weight=0)
        ttk.Label(gauche, text=tr("Scenes"), style="Titre.TLabel").pack(anchor="w")
        cadre_liste = ttk.Frame(gauche)
        cadre_liste.pack(fill="both", expand=True, pady=4)
        self.liste = tk.Listbox(cadre_liste, width=30, activestyle="none", exportselection=False,
                                font=("Segoe UI", 10))
        defil = ttk.Scrollbar(cadre_liste, orient="vertical", command=self.liste.yview)
        self.liste.configure(yscrollcommand=defil.set)
        self.liste.pack(side="left", fill="both", expand=True)
        defil.pack(side="right", fill="y")
        self.liste.bind("<<ListboxSelect>>", self._choix_scene)
        boutons = ttk.Frame(gauche)
        boutons.pack(fill="x")
        self.menu_modeles = tk.Menu(self, tearoff=0)
        for code, info in MODELES.items():
            self.menu_modeles.add_command(label=tr("{label} — {description}", label=modeles.libelle(info),
                                                  description=modeles.description(info)),
                                          command=lambda c=code: self.ajouter(c))
        self.menu_modeles.add_separator()
        self.menu_modeles.add_command(label=tr("Empty scene"), command=lambda: self.ajouter(None))
        for i, (texte, cmd) in enumerate([(tr("+ Add ▾"), self._menu_ajouter), (tr("Duplicate"), self.dupliquer),
                                          (tr("Delete"), self.supprimer), (tr("▲ Move up"), lambda: self.deplacer(-1)),
                                          (tr("▼ Move down"), lambda: self.deplacer(1))]):
            ttk.Button(boutons, text=texte, command=cmd).grid(row=i // 2, column=i % 2, sticky="ew", padx=1, pady=1)
        boutons.columnconfigure((0, 1), weight=1)
        ttk.Separator(gauche).pack(fill="x", pady=6)
        ttk.Label(gauche, text=tr("Project voice-over"), style="Titre.TLabel").pack(anchor="w")
        self.bouton_tts = ttk.Button(gauche, text=tr("Generate voice-overs (Qwen3-TTS)"),
                                      command=lambda: self.generer_voix())
        self.bouton_tts.pack(fill="x", pady=1)
        ttk.Button(gauche, text=tr("Export narrations (01.txt…)"), command=self.exporter_narrations).pack(fill="x", pady=1)
        ttk.Button(gauche, text=tr("Link a voice-over folder…"), command=self.associer_voix).pack(fill="x", pady=1)
        ttk.Label(gauche, text=tr("Illustrations"), style="Titre.TLabel").pack(anchor="w", pady=(6, 0))
        ttk.Button(gauche, text=tr("Custom illustrations (ChatGPT, ComfyUI)…"), command=self.illustrations_ia).pack(
            fill="x", pady=1)
        ttk.Label(gauche, text=tr("Publication"), style="Titre.TLabel").pack(anchor="w", pady=(6, 0))
        ttk.Button(gauche, text=tr("Export the thumbnail (PNG)…"), command=self.exporter_miniature).pack(fill="x", pady=1)
        ttk.Button(gauche, text=tr("Publication sheet (titles, description…)"), command=self.fiche_publication).pack(
            fill="x", pady=1)
        self.label_duree = ttk.Label(gauche, text="", foreground="#555")
        self.label_duree.pack(anchor="w", pady=(6, 0))

        # --- éditeur de scène ------------------------------------------
        milieu = ttk.Frame(corps, padding=(10, 4))
        corps.add(milieu, weight=1)
        ttk.Label(milieu, text=tr("Selected scene"), style="Titre.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        self.v_modele = tk.StringVar()
        self.v_titre = tk.StringVar()
        self.v_image = tk.StringVar()
        self.v_mode = tk.StringVar()
        self.v_dessin = tk.DoubleVar()
        self.v_pause = tk.DoubleVar()
        self.v_audio = tk.StringVar()
        self.v_caler = tk.BooleanVar()
        self.v_defil = tk.BooleanVar()
        self.v_sensibilite = tk.IntVar()

        r = 1
        ttk.Label(milieu, text=tr("Model")).grid(row=r, column=0, sticky="w", pady=3)
        cadre_mod = ttk.Frame(milieu)
        cadre_mod.grid(row=r, column=1, columnspan=3, sticky="ew")
        ttk.Combobox(cadre_mod, textvariable=self.v_modele, state="readonly", width=22,
                     values=[modeles.libelle(i) for i in MODELES.values()]).pack(side="left")
        self.lbl_modele = ttk.Label(cadre_mod, text="", foreground="#555", wraplength=250, justify="left")
        self.lbl_modele.pack(side="left", padx=8)
        r += 1
        self.lbl_titre = ttk.Label(milieu, text=tr("Title"), wraplength=95, justify="left")
        self.lbl_titre.grid(row=r, column=0, sticky="w", pady=3)
        ttk.Entry(milieu, textvariable=self.v_titre).grid(row=r, column=1, columnspan=3, sticky="ew")
        r += 1
        ttk.Label(milieu, text=tr("Visual")).grid(row=r, column=0, sticky="w", pady=3)
        cadre_vis = ttk.Frame(milieu)
        cadre_vis.grid(row=r, column=1, columnspan=3, sticky="ew")
        ttk.Button(cadre_vis, text=tr("Remove"), command=lambda: self.v_image.set("")).pack(side="right", padx=(2, 0))
        ttk.Button(cadre_vis, text=tr("Library…"), command=self._choisir_icone_visuel).pack(side="right", padx=2)
        ttk.Button(cadre_vis, text=tr("File…"), command=self._choisir_image).pack(side="right", padx=2)
        ttk.Entry(cadre_vis, textvariable=self.v_image).pack(side="left", fill="x", expand=True)
        r += 1
        self.lbl_texte = ttk.Label(milieu, text=tr("Text"), wraplength=95, justify="left")
        self.lbl_texte.grid(row=r, column=0, sticky="nw", pady=3)
        self.t_texte = tk.Text(milieu, height=4, wrap="word", font=("Segoe UI", 10), undo=True)
        self.t_texte.grid(row=r, column=1, columnspan=3, sticky="ew", pady=3)
        self.t_texte.bind("<<Modified>>", self._texte_modifie)
        r += 1
        cadre_aide = ttk.Frame(milieu)
        cadre_aide.grid(row=r, column=1, columnspan=3, sticky="ew")
        self.lbl_aide = ttk.Label(cadre_aide, text="", foreground="#555")
        self.lbl_aide.pack(side="left")
        ttk.Button(cadre_aide, text=tr("Insert a visual…"), command=self._inserer_icone).pack(side="right")
        r += 1
        ttk.Label(milieu, text=tr("Narration"), wraplength=95).grid(row=r, column=0, sticky="nw", pady=3)
        self.t_narration = tk.Text(milieu, height=2, wrap="word", font=("Segoe UI", 10), undo=True,
                                   foreground="#334")
        self.t_narration.grid(row=r, column=1, columnspan=3, sticky="ew", pady=3)
        self.t_narration.bind("<<Modified>>", self._narration_modifiee)
        r += 1
        ttk.Label(milieu, text=tr("Rendering")).grid(row=r, column=0, sticky="w", pady=3)
        ttk.Combobox(milieu, textvariable=self.v_mode, values=[tr(k) for k in MODES], state="readonly",
                     width=28).grid(row=r, column=1, sticky="w")
        r += 1
        ligne = ttk.Frame(milieu)
        ligne.grid(row=r, column=0, columnspan=4, sticky="w", pady=3)
        ttk.Label(ligne, text=tr("Drawing time (s)")).pack(side="left")
        self.spin_dessin = ttk.Spinbox(ligne, from_=0.5, to=120, increment=0.5, width=6, textvariable=self.v_dessin)
        self.spin_dessin.pack(side="left", padx=(6, 18))
        ttk.Label(ligne, text=tr("Pause at the end (s)")).pack(side="left")
        ttk.Spinbox(ligne, from_=0.5, to=60, increment=0.5, width=6, textvariable=self.v_pause).pack(side="left", padx=6)
        r += 1
        ttk.Label(milieu, text=tr("Voice-over")).grid(row=r, column=0, sticky="w", pady=3)
        cadre_voix = ttk.Frame(milieu)
        cadre_voix.grid(row=r, column=1, columnspan=3, sticky="ew")
        ttk.Button(cadre_voix, text=tr("Remove"), command=lambda: self.v_audio.set("")).pack(side="right", padx=(2, 0))
        ttk.Button(cadre_voix, text=tr("File…"), command=self._choisir_audio).pack(side="right", padx=2)
        ttk.Button(cadre_voix, text=tr("▶"), width=3, command=self._ecouter_voix).pack(side="right", padx=2)
        ttk.Button(cadre_voix, text=tr("Generate"), command=lambda: self.generer_voix([self.index])).pack(side="right", padx=2)
        ttk.Entry(cadre_voix, textvariable=self.v_audio).pack(side="left", fill="x", expand=True)
        r += 1
        ttk.Checkbutton(milieu, text=tr("Fit the scene duration to the voice-over"),
                        variable=self.v_caler).grid(row=r, column=1, columnspan=3, sticky="w")
        r += 1
        ttk.Checkbutton(milieu, text=tr("Scrolling text (the Text is displayed large and scrolls during playback)"),
                        variable=self.v_defil).grid(row=r, column=1, columnspan=3, sticky="w")
        r += 1
        ttk.Label(milieu, text=tr("Details extracted")).grid(row=r, column=0, sticky="w", pady=3)
        cadre_s = ttk.Frame(milieu)
        cadre_s.grid(row=r, column=1, columnspan=3, sticky="ew")
        ttk.Label(cadre_s, text=tr("few")).pack(side="left", padx=(4, 0))
        ttk.Scale(cadre_s, from_=0, to=100, variable=self.v_sensibilite,
                  command=lambda v: self.v_sensibilite.set(int(float(v)))).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Label(cadre_s, text=tr("many")).pack(side="left")
        r += 1
        ttk.Label(milieu, text=tr("Preview of the finished scene"), style="Titre.TLabel").grid(
            row=r, column=0, columnspan=4, sticky="w", pady=(10, 2))
        r += 1
        self.canvas = tk.Canvas(milieu, background="#d9d9d9", highlightthickness=0)
        self.canvas.grid(row=r, column=0, columnspan=4, sticky="nsew")
        self.canvas.bind("<Configure>", lambda e: self._planifier_apercu(50))
        milieu.columnconfigure(1, weight=1)
        milieu.rowconfigure(r, weight=1)

        for v in (self.v_modele, self.v_titre, self.v_image, self.v_mode, self.v_dessin, self.v_pause,
                  self.v_audio, self.v_caler, self.v_defil, self.v_sensibilite):
            v.trace_add("write", lambda *a: self._formulaire_modifie())

        # --- réglages du projet ----------------------------------------
        droite = ttk.Frame(corps, padding=(10, 4))
        corps.add(droite, weight=0)
        ttk.Label(droite, text=tr("Video settings"), style="Titre.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        self.v_format = tk.StringVar()
        self.v_fps = tk.StringVar()
        self.v_main = tk.StringVar()
        self.v_transition = tk.StringVar()
        self.v_rythme = tk.StringVar()
        self.v_sous_titres = tk.StringVar()
        self.v_langue = tk.StringVar()
        self.v_ducking = tk.BooleanVar(value=True)
        self.v_normaliser = tk.BooleanVar(value=True)
        self.v_musique = tk.StringVar()
        self.v_volume = tk.IntVar()
        self.v_police = tk.StringVar()

        r = 1
        ttk.Label(droite, text=tr("Format")).grid(row=r, column=0, sticky="w", pady=3)
        ttk.Combobox(droite, textvariable=self.v_format, values=[tr(k) for k in FORMATS], state="readonly",
                     width=30).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        ttk.Label(droite, text=tr("Frames/s")).grid(row=r, column=0, sticky="w", pady=3)
        ttk.Combobox(droite, textvariable=self.v_fps, values=["24", "25", "30", "50", "60"], state="readonly",
                     width=6).grid(row=r, column=1, sticky="w")
        r += 1
        ttk.Label(droite, text=tr("Hand")).grid(row=r, column=0, sticky="w", pady=3)
        self.combo_main = ttk.Combobox(droite, textvariable=self.v_main, state="readonly",
                                       values=[tr(k) for k in MAINS] + [tr("Custom image…")], width=22)
        self.combo_main.grid(row=r, column=1, columnspan=2, sticky="ew")
        self.combo_main.bind("<<ComboboxSelected>>", self._choix_main)
        r += 1
        ttk.Label(droite, text=tr("Transition")).grid(row=r, column=0, sticky="w", pady=3)
        ttk.Combobox(droite, textvariable=self.v_transition, values=[tr(k) for k in TRANSITIONS], state="readonly",
                     width=22).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        ttk.Label(droite, text=tr("Pace")).grid(row=r, column=0, sticky="w", pady=3)
        ttk.Combobox(droite, textvariable=self.v_rythme, values=[tr(k) for k in RYTHMES], state="readonly",
                     width=22).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        # Langue des textes de la vidéo (échantillons, fin de vidéo, publication, prompts) : celle du projet, pas de
        # l'interface. Les noms s'affichent dans leur propre langue, tels quels.
        ttk.Label(droite, text=tr("Project language")).grid(row=r, column=0, sticky="w", pady=3)
        ttk.Combobox(droite, textvariable=self.v_langue, values=list(i18n.LANGUES.values()), state="readonly",
                     width=22).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        ttk.Label(droite, text=tr("Subtitles")).grid(row=r, column=0, sticky="w", pady=3)
        ttk.Combobox(droite, textvariable=self.v_sous_titres, values=[tr(k) for k in SOUS_TITRES], state="readonly",
                     width=22).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        ttk.Button(droite, text=tr("Set up for a Short (vertical, pace, cuts, karaoke)"),
                   command=self.regler_short).grid(row=r, column=0, columnspan=3, sticky="ew", pady=(0, 4))
        r += 1
        ttk.Label(droite, text=tr("Colors")).grid(row=r, column=0, sticky="w", pady=3)
        cadre_c = ttk.Frame(droite)
        cadre_c.grid(row=r, column=1, columnspan=2, sticky="w")
        self.b_fond = tk.Button(cadre_c, text=tr("Background"), width=8, relief="groove", command=lambda: self._couleur("fond"))
        self.b_fond.pack(side="left", padx=(0, 4))
        self.b_encre = tk.Button(cadre_c, text=tr("Ink"), width=8, relief="groove", command=lambda: self._couleur("encre"))
        self.b_encre.pack(side="left")
        r += 1
        ttk.Label(droite, text=tr("Font")).grid(row=r, column=0, sticky="w", pady=3)
        ttk.Entry(droite, textvariable=self.v_police, state="readonly").grid(row=r, column=1, sticky="ew")
        cadre_p = ttk.Frame(droite)
        cadre_p.grid(row=r + 1, column=1, columnspan=2, sticky="w")
        ttk.Button(cadre_p, text=tr("Browse…"), command=self._choisir_police).pack(side="left")
        ttk.Button(cadre_p, text=tr("Default"), command=lambda: self._regler("police", "")).pack(side="left", padx=4)
        r += 2
        ttk.Separator(droite).grid(row=r, column=0, columnspan=3, sticky="ew", pady=8)
        r += 1
        ttk.Label(droite, text=tr("Background music")).grid(row=r, column=0, columnspan=3, sticky="w")
        r += 1
        ttk.Entry(droite, textvariable=self.v_musique, state="readonly").grid(row=r, column=0, columnspan=3, sticky="ew")
        r += 1
        cadre_m = ttk.Frame(droite)
        cadre_m.grid(row=r, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Button(cadre_m, text=tr("Browse…"), command=self._choisir_musique).pack(side="left")
        ttk.Button(cadre_m, text=tr("Remove"), command=lambda: self._regler("musique", "")).pack(side="left", padx=4)
        r += 1
        ttk.Label(droite, text=tr("Volume")).grid(row=r, column=0, sticky="w")
        ttk.Scale(droite, from_=0, to=60, variable=self.v_volume,
                  command=lambda v: self.v_volume.set(int(float(v)))).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        cadre_a = ttk.Frame(droite)
        cadre_a.grid(row=r, column=0, columnspan=3, sticky="w")
        ttk.Checkbutton(cadre_a, text=tr("Music ducked under the voice"), variable=self.v_ducking).pack(side="left")
        ttk.Checkbutton(cadre_a, text=tr("Normalized level (−14 LUFS)"), variable=self.v_normaliser).pack(side="left", padx=6)
        r += 1
        ttk.Separator(droite).grid(row=r, column=0, columnspan=3, sticky="ew", pady=8)
        r += 1
        aide = tr("Tips\n"
                  "• “+ Add ▾” offers ready-made scenes (list, steps, key figure…).\n"
                  "• “Icon…” opens 4,800 free icons; SVG files are drawn stroke by stroke.\n"
                  "• Line drawings on a white background (PNG) give the best effect.\n"
                  "• Add a voice-over per scene: the drawing time adjusts to it.\n"
                  "• “AI assistant…”: an AI turns your text into scenes and narrations.\n"
                  "• A text plan “# Title” followed by the text creates all the scenes at once.\n"
                  "• Ctrl+S: save.")
        ttk.Label(droite, text=aide, foreground="#555", wraplength=300, justify="left").grid(
            row=r, column=0, columnspan=3, sticky="w")
        droite.columnconfigure(1, weight=1)

        for v in (self.v_format, self.v_fps, self.v_transition, self.v_rythme, self.v_sous_titres, self.v_langue):
            v.trace_add("write", lambda *a: self._reglages_modifies())
        for v in (self.v_volume, self.v_ducking, self.v_normaliser):
            v.trace_add("write", lambda *a: self._reglages_modifies(apercu=False))

        # --- barre d'état ------------------------------------------------
        etat = ttk.Frame(self, padding=(8, 4))
        etat.pack(fill="x", side="bottom")
        self.label_etat = ttk.Label(etat, text=tr("Ready."))
        self.label_etat.pack(side="left")
        self.bouton_annuler = ttk.Button(etat, text=tr("Cancel"), command=self._annuler, state="disabled")
        self.bouton_annuler.pack(side="right")
        self.barre = ttk.Progressbar(etat, length=320, maximum=1.0)
        self.barre.pack(side="right", padx=8)
        ttk.Label(etat, text=tr("v{version}", version=__version__), foreground="#888").pack(side="right", padx=8)

    # ------------------------------------------------------------ données
    @property
    def scene(self) -> Scene:
        return self.projet.scenes[self.index]

    def _rafraichir_tout(self) -> None:
        self._chargement = True
        p = self.projet
        self.v_format.set(_cle(FORMATS, (p.largeur, p.hauteur)) if (p.largeur, p.hauteur) in FORMATS.values()
                          else tr("{width} × {height}", width=p.largeur, height=p.hauteur))
        self.v_fps.set(str(p.fps))
        self.v_main.set(_cle(MAINS, p.main) if p.main in MAINS.values() else tr("Custom image…"))
        self.v_transition.set(_cle(TRANSITIONS, p.transition))
        self.v_rythme.set(_cle(RYTHMES, p.rythme))
        self.v_sous_titres.set(_cle(SOUS_TITRES, p.sous_titres))
        self.v_langue.set(i18n.LANGUES.get(p.langue) or i18n.LANGUES[i18n.CODE_PAR_DEFAUT])
        self.v_ducking.set(p.ducking)
        self.v_normaliser.set(p.normaliser)
        self.v_musique.set(Path(p.musique).name if p.musique else "")
        self.v_volume.set(int(round(p.volume_musique * 100)))
        self.v_police.set(Path(p.police).name if p.police else tr("Handwritten (built-in)"))
        self.b_fond.configure(background=p.fond)
        self.b_encre.configure(background=p.encre, foreground="white")
        self._chargement = False
        self._rafraichir_liste()
        self._charger_scene()
        self._maj_titre()

    def _rafraichir_liste(self) -> None:
        self.liste.delete(0, "end")
        for i, s in enumerate(self.projet.scenes, start=1):
            nom = s.titre or (s.texte.split("\n")[0][:30] if s.texte else "") or \
                  (Path(s.image).name if s.image else tr("(empty)"))
            marque = " ♪" if s.audio else ""
            genre = "" if s.modele == "libre" else tr("  [{label}]", label=modeles.libelle(MODELES.get(s.modele, MODELES["libre"])))
            if s.defilement:
                genre = tr("  [Scrolling text]")
            self.liste.insert("end", tr("{i}. {name}{mark}{tag}", i=f"{i:>2}", name=nom, mark=marque, tag=genre))
        self.index = min(self.index, len(self.projet.scenes) - 1)
        self.liste.selection_clear(0, "end")
        self.liste.selection_set(self.index)
        self.liste.see(self.index)
        total = sum(s.duree_dessin + s.pause + 0.35 for s in self.projet.scenes)
        n = len(self.projet.scenes)
        self.label_duree.configure(text=tr_n("{n} scene · ≈ {min} min {sec} s\n(excluding voice-over syncing)",
                                             "{n} scenes · ≈ {min} min {sec} s\n(excluding voice-over syncing)",
                                             n, n=n, min=int(total // 60), sec=f"{int(total % 60):02d}"))

    def _charger_scene(self) -> None:
        self._chargement = True
        s = self.scene
        self.v_modele.set(modeles.libelle(MODELES.get(s.modele, MODELES["libre"])))
        self._maj_aides()
        self.v_titre.set(s.titre)
        self.v_image.set(s.image)
        self.t_texte.delete("1.0", "end")
        self.t_texte.insert("1.0", s.texte)
        self.t_narration.delete("1.0", "end")
        self.t_narration.insert("1.0", s.narration)
        self.t_narration.edit_modified(False)
        self.t_texte.edit_modified(False)
        self.v_mode.set(_cle(MODES, s.mode))
        self.v_dessin.set(s.duree_dessin)
        self.v_pause.set(s.pause)
        self.v_audio.set(s.audio)
        self.v_caler.set(s.caler_sur_audio)
        self.v_defil.set(s.defilement)
        self.v_sensibilite.set(s.sensibilite)
        self._chargement = False
        self._maj_etat_duree()
        self._planifier_apercu(10)

    def _formulaire_modifie(self) -> None:
        if self._chargement:
            return
        s = self.scene
        for code, info in MODELES.items():
            if modeles.libelle(info) == self.v_modele.get() and code != s.modele:
                s.modele = code
                self._maj_aides()
        s.titre = self.v_titre.get()
        s.image = self.v_image.get().strip().strip('"')
        s.mode = _valeur(MODES, self.v_mode.get(), "couleur")
        for attr, var in (("duree_dessin", self.v_dessin), ("pause", self.v_pause)):
            try:
                setattr(s, attr, max(0.5, float(var.get())))
            except (tk.TclError, ValueError):
                pass
        s.audio = self.v_audio.get().strip().strip('"')
        s.caler_sur_audio = bool(self.v_caler.get())
        s.defilement = bool(self.v_defil.get())
        s.sensibilite = int(self.v_sensibilite.get())
        self._marquer_modifie()
        self._maj_etat_duree()
        sel = self.index
        self._rafraichir_liste()
        self.index = sel
        self._planifier_apercu()

    def _narration_modifiee(self, _event=None) -> None:
        if not self.t_narration.edit_modified():
            return
        self.t_narration.edit_modified(False)
        if self._chargement:
            return
        self.scene.narration = self.t_narration.get("1.0", "end-1c")
        self._marquer_modifie()

    def _texte_modifie(self, _event=None) -> None:
        if not self.t_texte.edit_modified():
            return
        self.t_texte.edit_modified(False)
        if self._chargement:
            return
        self.scene.texte = self.t_texte.get("1.0", "end-1c")
        self._formulaire_modifie()

    def _maj_aides(self) -> None:
        info = MODELES.get(self.scene.modele, MODELES["libre"])
        self.lbl_modele.configure(text=modeles.description(info))
        self.lbl_titre.configure(text=modeles.aide_titre(info))
        self.lbl_texte.configure(text=tr("Text"))
        self.lbl_aide.configure(text=modeles.aide_texte(info))

    def _maj_etat_duree(self) -> None:
        cale = bool(self.scene.audio) and self.scene.caler_sur_audio
        self.spin_dessin.configure(state="disabled" if cale else "normal")

    def _reglages_modifies(self, apercu: bool = True) -> None:
        if self._chargement:
            return
        p = self.projet
        dimensions = _valeur(FORMATS, self.v_format.get())
        if dimensions is not None:
            p.largeur, p.hauteur = dimensions
        try:
            p.fps = int(self.v_fps.get())
        except ValueError:
            pass
        p.transition = _valeur(TRANSITIONS, self.v_transition.get(), "glisser")
        p.rythme = _valeur(RYTHMES, self.v_rythme.get(), "normal")
        p.sous_titres = _valeur(SOUS_TITRES, self.v_sous_titres.get(), "")
        langue = {nom: code for code, nom in i18n.LANGUES.items()}.get(self.v_langue.get())
        if langue:                      # nom affiché → code de langue ; un texte qui n'en est pas un ne change rien
            p.langue = langue
        try:
            p.volume_musique = int(self.v_volume.get()) / 100
            p.ducking, p.normaliser = bool(self.v_ducking.get()), bool(self.v_normaliser.get())
        except tk.TclError:
            pass
        self._marquer_modifie()
        if apercu:
            self._planifier_apercu()

    def _regler(self, attr: str, valeur) -> None:
        setattr(self.projet, attr, valeur)
        self._marquer_modifie()
        self._rafraichir_tout()

    def _marquer_modifie(self) -> None:
        if not self.modifie:
            self.modifie = True
            self._maj_titre()

    def _maj_titre(self) -> None:
        nom = self.chemin.name if self.chemin else tr("Untitled")
        self.title(tr("{modified}{name} — {app}", modified="● " if self.modifie else "", name=nom, app=TITRE_APP))

    # ----------------------------------------------------------- scènes
    def _choix_scene(self, _event=None) -> None:
        sel = self.liste.curselection()
        if sel and sel[0] != self.index:
            self.index = sel[0]
            self._charger_scene()

    def _menu_ajouter(self) -> None:
        x, y = self.winfo_pointerxy()
        try:
            self.menu_modeles.tk_popup(x, y)
        finally:
            self.menu_modeles.grab_release()

    def ajouter(self, modele: str | None = None) -> None:
        self.projet.scenes.insert(self.index + 1, scene_exemple(modele, self.projet.langue) if modele else Scene())
        self.index += 1
        self._marquer_modifie()
        self._rafraichir_liste()
        self._charger_scene()

    def dupliquer(self) -> None:
        self.projet.scenes.insert(self.index + 1, deepcopy(self.scene))
        self.index += 1
        self._marquer_modifie()
        self._rafraichir_liste()
        self._charger_scene()

    def supprimer(self) -> None:
        if len(self.projet.scenes) == 1:
            self.projet.scenes[0] = Scene()
        else:
            del self.projet.scenes[self.index]
            self.index = max(0, self.index - 1)
        self._marquer_modifie()
        self._rafraichir_liste()
        self._charger_scene()

    def deplacer(self, sens: int) -> None:
        j = self.index + sens
        if 0 <= j < len(self.projet.scenes):
            sc = self.projet.scenes
            sc[self.index], sc[j] = sc[j], sc[self.index]
            self.index = j
            self._marquer_modifie()
            self._rafraichir_liste()

    # ----------------------------------------------------------- fichiers
    def _choisir_image(self) -> None:
        f = filedialog.askopenfilename(title=tr("Choose an image"),
                                       filetypes=[(tr(libelle), motif) for libelle, motif in TYPES_IMAGE])
        if f:
            self.v_image.set(f)

    def _choisir_icone_visuel(self) -> None:
        SelecteurIcones(self, self.v_image.set)

    def _inserer_icone(self) -> None:
        def inserer(source):
            nom = source[len(PREFIXE_ICONE):] if source.startswith(PREFIXE_ICONE) else source
            debut = self.t_texte.index("insert linestart")
            ligne = self.t_texte.get(debut, f"{debut} lineend")
            import re
            m = re.match(r"^\s*\[[^\]]*\]\s*", ligne)
            if m:  # remplace l'icône existante de la ligne
                self.t_texte.delete(debut, f"{debut}+{len(m.group(0))}c")
            self.t_texte.insert(debut, f"[{nom}] ")
            self.t_texte.focus_set()
        SelecteurIcones(self, inserer)

    def _choisir_audio(self) -> None:
        f = filedialog.askopenfilename(title=tr("Choose the voice-over"),
                                       filetypes=[(tr(libelle), motif) for libelle, motif in TYPES_AUDIO])
        if f:
            self.v_audio.set(f)

    def _choisir_musique(self) -> None:
        f = filedialog.askopenfilename(title=tr("Choose the background music"),
                                       filetypes=[(tr(libelle), motif) for libelle, motif in TYPES_AUDIO])
        if f:
            self._regler("musique", f)

    def _choisir_police(self) -> None:
        f = filedialog.askopenfilename(title=tr("Choose a font"), filetypes=[(tr("Fonts"), "*.ttf *.otf")])
        if f:
            self._regler("police", f)

    def _choix_main(self, _event=None) -> None:
        main = _valeur(MAINS, self.v_main.get())      # libellé affiché → valeur interne
        if main is not None:
            self._regler("main", main)
        else:
            f = filedialog.askopenfilename(
                title=tr("Transparent PNG of a hand (pen tip at the bottom left)"),
                filetypes=[(tr("Transparent PNG"), "*.png")])
            if f:
                self.projet.pointe_main = None
                self._regler("main", f)
            else:
                self._rafraichir_tout()

    def _couleur(self, attr: str) -> None:
        actuelle = getattr(self.projet, attr)
        res = colorchooser.askcolor(color=actuelle, title=tr("Choose a color"))
        if res and res[1]:
            self._regler(attr, res[1])
            self._planifier_apercu()

    def _confirmer_abandon(self) -> bool:
        if not self.modifie:
            return True
        rep = messagebox.askyesnocancel(TITRE_APP, tr("Save the project changes?"))
        if rep is None:
            return False
        if rep:
            return self.enregistrer()
        return True

    def nouveau(self) -> None:
        if self._confirmer_abandon():
            self.projet, self.chemin, self.modifie, self.index = \
                Projet(scenes=[Scene()], langue=i18n.langue_courante()), None, False, 0
            self._rafraichir_tout()

    def ouvrir(self) -> None:
        if not self._confirmer_abandon():
            return
        f = filedialog.askopenfilename(title=tr("Open a project"),
                                       filetypes=[(tr(libelle), motif) for libelle, motif in TYPES_PROJET])
        if f:
            self._charger(Path(f))

    def _charger(self, chemin: Path) -> None:
        try:
            self.projet = Projet.charger(chemin)
            if not self.projet.scenes:
                self.projet.scenes.append(Scene())
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITRE_APP, tr("Cannot open the project:\n{error}", error=e))
            return
        self.chemin, self.modifie, self.index = chemin, False, 0
        self._rafraichir_tout()

    def enregistrer(self) -> bool:
        if self.chemin is None:
            return self.enregistrer_sous()
        try:
            self.projet.enregistrer(self.chemin)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITRE_APP, tr("Could not save the project:\n{e}", e=e))
            return False
        self.modifie = False
        self._maj_titre()
        self.label_etat.configure(text=tr("Project saved: {path}", path=self.chemin))
        return True

    def enregistrer_sous(self) -> bool:
        f = filedialog.asksaveasfilename(title=tr("Save the project"), defaultextension=".json",
                                         filetypes=[(tr(libelle), motif) for libelle, motif in TYPES_PROJET])
        if not f:
            return False
        self.chemin = Path(f)
        return self.enregistrer()

    def importer_plan(self) -> None:
        f = filedialog.askopenfilename(title=tr("Text plan (# Title, then text)"),
                                       filetypes=[(tr("Text"), "*.txt *.md"), (tr("All files"), "*.*")])
        if not f:
            return
        scenes = depuis_plan_texte(Path(f).read_text(encoding="utf-8", errors="replace"))
        if not scenes:
            messagebox.showinfo(TITRE_APP, tr("No scene found in this file."))
            return
        vide = len(self.projet.scenes) == 1 and not (self.scene.titre or self.scene.texte or self.scene.image)
        if vide:
            self.projet.scenes = scenes
        else:
            self.projet.scenes.extend(scenes)
        self._marquer_modifie()
        self._rafraichir_tout()
        self.label_etat.configure(text=tr_n("{n} scene imported. Add images and voice-over to it.",
                                            "{n} scenes imported. Add images and voice-over to them.",
                                            len(scenes), n=len(scenes)))

    # ----------------------------------------------------------- IA et voix off
    def assistant_ia(self) -> None:
        AssistantIA(self)

    def appliquer_ia(self, reponse: str, remplacer: bool, short: bool = False, voix: bool = False,
                     auto: list[str] | None = None) -> bool:
        from .ia import ReponseIllisible, projet_depuis_ia
        try:
            nouveau, remarques = projet_depuis_ia(reponse, self.projet, short=short)
        except ReponseIllisible as e:
            messagebox.showerror(TITRE_APP, tr("Cannot read the AI response:\n\n{e}\n\n"
                                               "Check that you copied the whole response (it must contain the JSON).",
                                               e=e))
            return False
        self._integrer(nouveau, remplacer, short)
        if auto is not None:
            self.lancer_auto(auto, self._resume_creation(nouveau, short, remarques))
        else:
            self._annoncer_creation(nouveau, short, remarques, voix=voix)
        return True

    def appliquer_texte_defilant(self, texte: str, remplacer: bool, short: bool = False, voix: bool = False,
                                 auto: list[str] | None = None) -> bool:
        """Sans IA : le texte devient des scènes « texte défilant » lues par la voix off."""
        from .ia import ReponseIllisible, projet_texte_defilant
        try:
            nouveau = projet_texte_defilant(texte, self.projet, short=short)
        except ReponseIllisible as e:
            messagebox.showinfo(TITRE_APP, str(e))
            return False
        self.projet.transition = nouveau.transition
        self._integrer(nouveau, remplacer, short)
        if auto is not None:
            self.lancer_auto(auto, self._resume_creation(nouveau, short, []))
        else:
            self._annoncer_creation(nouveau, short, [], defilant=True, voix=voix)
        return True

    def _integrer(self, nouveau: Projet, remplacer: bool, short: bool) -> None:
        vide = len(self.projet.scenes) == 1 and not (self.scene.titre or self.scene.texte or self.scene.image)
        if short:  # format vertical pour tout le projet
            self.projet.largeur, self.projet.hauteur = nouveau.largeur, nouveau.hauteur
            self.projet.transition = nouveau.transition
        if remplacer or vide:
            self.projet.scenes = nouveau.scenes
            self.index = 0
        else:
            self.index = len(self.projet.scenes)
            self.projet.scenes.extend(nouveau.scenes)
        self._marquer_modifie()
        self._rafraichir_tout()

    def _resume_creation(self, nouveau: Projet, short: bool, remarques: list[str]) -> str:
        from .ia import duree_totale
        duree = duree_totale(self.projet)
        valeurs = {"n": len(nouveau.scenes), "format": tr(" (Short)") if short else "",
                   "m": int(duree // 60), "s": f"{int(duree % 60):02d}"}
        if remarques:  # « {format} » : « (Short) » ou rien — un libellé entre parenthèses, jamais un morceau de phrase
            return tr_n("Scenes: {n}{format}, estimated duration {m} min {s} s, {r} automatic correction.",
                        "Scenes: {n}{format}, estimated duration {m} min {s} s, {r} automatic corrections.",
                        len(remarques), **valeurs, r=len(remarques))
        return tr("Scenes: {n}{format}, estimated duration {m} min {s} s.", **valeurs)

    # ------------------------------------------------------------ pilote automatique
    def lancer_auto(self, etapes: list[str], premiere_note: str = "") -> None:
        """Enchaîne, sans aucune question, les étapes « illustrations », « voix » et « video »."""
        from . import automatique
        if self._auto is not None or self._arret is not None:
            messagebox.showinfo(TITRE_APP, tr("A task is already running: wait for it to finish."))
            return
        self._auto, self._auto_bilan, self._auto_debut = [e for e in automatique.ETAPES if e in etapes], [], time.time()
        if premiere_note:
            self._auto_bilan.append(premiere_note)
        if self.chemin is None:  # rangé tout seul : un dossier par vidéo dans Documents\Whiteboard Studio
            self.chemin = automatique.chemin_projet_auto(self.projet)
        if not self.enregistrer():
            self._auto = None
            return
        self._auto_bilan.append(tr("Project: {path}", path=self.chemin))
        self._auto_suivante()

    def _auto_suivante(self, note: str | None = None) -> None:
        if note:
            self._auto_bilan.append(note)
        if self._auto is None:
            return
        if not self._auto:
            self._auto_fin()
            return
        etape = self._auto.pop(0)
        if etape == "illustrations":
            from . import automatique
            indices = automatique.scenes_a_illustrer(self.projet)
            if not indices:
                self.after(10, self._auto_suivante, tr("Illustrations: no scene to illustrate."))
                return
            self._occupe(True)

            def etat(t):
                self.label_etat.configure(text=tr("Autopilot · illustrations · {text}", text=t))

            def fin(t):
                self._arret_illus = None
                self._occupe(False)
                if self._auto is not None:
                    self.after(10, self._auto_suivante, tr("Illustrations: {report}", report=t))

            self._arret_illus = self.dessiner_illustrations(self, etat, fin, indices, silencieux=True)
            if self._arret_illus is None and self._auto is not None and self._arret is None:
                self._occupe(False)  # rien n'a démarré : fin() a déjà été appelée
        elif etape == "voix":
            raison = self.generer_voix(auto=True)
            if raison:
                self.after(10, self._auto_suivante, tr("Voice-over: {reason}", reason=raison))
        elif etape == "video":
            sortie = self.chemin.with_suffix(".mp4")
            self.label_etat.configure(text=tr("Autopilot · building the video…"))
            self._demarrer_rendu(str(sortie), echelle=1.0, indices=None, ouvrir=False, auto=True)

    def _auto_arreter(self, note: str) -> None:
        if self._auto is not None:
            self._auto = []
            self._auto_bilan.append(note)
            self._auto_fin(interrompu=True)

    def _auto_fin(self, interrompu: bool = False) -> None:
        self._auto = None
        if self.chemin is not None:
            self.enregistrer()
        ecoule = time.time() - self._auto_debut
        video = self.chemin.with_suffix(".mp4") if self.chemin else None
        # Les notes « Vidéo : … » du bilan sont écrites par _lire_file : le préfixe cherché passe par tr(), lui aussi
        prete = video is not None and video.exists() and not interrompu and \
            any(l.startswith(tr("Video: {path}", path="")) for l in self._auto_bilan)
        valeurs = {"m": int(ecoule // 60), "s": f"{int(ecoule % 60):02d}"}
        texte = (tr("Autopilot interrupted in {m} min {s} s.", **valeurs) if interrompu
                 else tr("Autopilot finished in {m} min {s} s.", **valeurs))
        texte += "\n\n• " + "\n• ".join(self._auto_bilan)
        self.label_etat.configure(text=tr("Video ready: {path}", path=video) if prete else tr("Autopilot finished."))
        if prete:
            if messagebox.askyesno(TITRE_APP, texte + "\n\n" + tr("Open the video now?")):
                ouvrir_fichier(str(video))
        else:
            messagebox.showinfo(TITRE_APP, texte)

    def _annoncer_creation(self, nouveau: Projet, short: bool, remarques: list[str], defilant: bool = False,
                           voix: bool = False) -> None:
        """Compte rendu de la création ; avec `voix`, enchaîne sur la génération des voix off."""
        from . import tts
        from .ia import duree_totale
        voix_pretes = ""
        if voix:
            try:
                tts.verifier_reglages(self.reglages)
            except tts.ErreurTTS as e:
                voix_pretes = str(e)
            else:
                if self._arret is not None:
                    voix_pretes = tr("A render is in progress: start the voice-over once it is finished.")
        lancer_voix = voix and not voix_pretes
        duree = duree_totale(self.projet)
        valeurs = {"m": int(duree // 60), "s": f"{int(duree % 60):02d}"}
        if short:  # format vertical pour tout le projet
            msg = tr_n("{n} scene created in Short format (1080 × 1920). Estimated duration: {m} min {s} s.",
                       "{n} scenes created in Short format (1080 × 1920). Estimated duration: {m} min {s} s.",
                       len(nouveau.scenes), n=len(nouveau.scenes), **valeurs)
        else:
            msg = tr_n("{n} scene created. Estimated duration: {m} min {s} s.",
                       "{n} scenes created. Estimated duration: {m} min {s} s.",
                       len(nouveau.scenes), n=len(nouveau.scenes), **valeurs)
        if short and duree > 60:
            msg += "\n\n" + tr("Warning: that is more than one minute. YouTube accepts Shorts up to 3 minutes, "
                                  "but under one minute remains the most effective: shorten a few narrations "
                                  "or delete a scene.")
        if remarques:
            msg += "\n\n" + tr("Automatic corrections:") + "\n• " + "\n• ".join(remarques[:15])
            if len(remarques) > 15:
                msg += "\n" + tr_n("… and {n} other.", "… and {n} others.", len(remarques) - 15, n=len(remarques) - 15)
        if lancer_voix:
            msg += "\n\n" + tr("The voice-over will now be generated with Qwen3-TTS (progress at the bottom of the "
                                  "main window). You can keep working in the meantime.")
        elif voix:
            msg += ("\n\n" + tr("Voice-over not started: {reason}", reason=voix_pretes) + "\n"
                    + tr("Once this is fixed, click on “Generate voice-overs (Qwen3-TTS)”."))
        else:
            msg += "\n\n" + tr("Next step: “Generate voice-overs (Qwen3-TTS)”, or “Export narrations (01.txt…)” for another "
                                  "speech synthesis tool.")
        if defilant:
            msg += "\n\n" + tr("Each scene displays its passage of the text, which scrolls while the voice-over reads "
                                  "it. The text is cut into passages of about 30 seconds, never splitting a sentence.")
        else:
            msg += "\n\n" + tr("Optional: “Custom illustrations (ChatGPT, ComfyUI)…” has an image drawn for each scene, "
                                  "automatically (ChatGPT through the subscription, or ComfyUI locally) or by "
                                  "copy-paste.")
        messagebox.showinfo(TITRE_APP, msg)
        if lancer_voix:
            self.generer_voix()

    def illustrations_ia(self) -> None:
        from .illustrations import illustrable
        if not any(illustrable(s) for s in self.projet.scenes):
            messagebox.showinfo(TITRE_APP, tr("No scene can receive an illustration: scenes must use the "
                                              "“Image and text”, “Chapter title”, “List” or “Key figure” model."))
            return
        FenetreIllustrations(self)

    def _demandes_illustrations(self, indices: list[int] | None, descriptions: dict | None,
                                style: str | None) -> tuple[list, str]:
        """Clés des images attendues (conservées dans le projet) et style retenu."""
        from . import illustrations as I
        if indices is None:
            indices = [i for i, s in enumerate(self.projet.scenes) if I.illustrable(s) and I.coche_par_defaut(s)]
        if not indices:
            return [], ""
        if style is not None:
            style = style.strip()
            if style != (self.reglages.style_illustrations or I.STYLE_PAR_DEFAUT):
                self.reglages.style_illustrations = "" if style == I.STYLE_PAR_DEFAUT else style
                self.reglages.enregistrer()
        demandes = I.preparer(self.projet, indices, descriptions or {})
        self._marquer_modifie()
        if self.chemin is not None:
            self.enregistrer()  # les noms de fichiers attendus doivent être conservés
        return demandes, style or self.reglages.style_illustrations

    def preparer_illustrations(self, indices: list[int] | None = None, descriptions: dict | None = None,
                               style: str | None = None, sujet: str = "") -> list[str]:
        """Prompt des illustrations (par lots). Sans `indices` : scènes proposées par défaut."""
        from . import illustrations as I
        demandes, style = self._demandes_illustrations(indices, descriptions, style)
        return I.prompts(self.projet, demandes, style, sujet) if demandes else []

    def dessiner_illustrations(self, parent, etat, fin, indices: list[int] | None = None,
                               descriptions: dict | None = None, style: str | None = None, sujet: str = "",
                               seulement_manquantes: bool = True, moteur: str | None = None,
                               silencieux: bool = False) -> threading.Event | None:
        """Illustrations dessinées par ChatGPT (Codex, abonnement) ou ComfyUI (local), en arrière-plan.

        `etat(texte)` reçoit l'avancement, `fin(texte)` le compte rendu ; tous deux sont appelés
        dans le fil de l'interface. Renvoie l'événement qui permet d'arrêter, ou None.
        """
        from . import forfait
        from . import illustrations as I
        if self.chemin is None:
            messagebox.showinfo(TITRE_APP, tr("Save the project first: the images will be stored next to it."),
                                parent=parent)
            if not self.enregistrer_sous():
                return None
        demandes, style = self._demandes_illustrations(indices, descriptions, style)
        dossier = self.chemin.parent / f"{self.chemin.stem}_illustrations"
        if seulement_manquantes:
            demandes = [d for d in demandes if I.manque_image(self.projet, d, dossier)]
        if not demandes:
            fin(tr("Nothing to draw: the selected scenes already have their illustration."))
            return None
        moteur = moteur or self.reglages.moteur_images
        reglages = deepcopy(self.reglages)
        # Les prompts sont préparés ici, dans le fil de l'interface : le fil de travail ne lit pas le projet
        if moteur == "comfyui":
            from . import comfyui
            if comfyui.installation(reglages.comfyui_dossier) is None and not comfyui.Serveur(reglages).repond():
                if not silencieux and messagebox.askyesno(TITRE_APP, tr("ComfyUI is not installed yet (or its folder "
                                                                       "is not indicated).\n\nOpen the ComfyUI "
                                                                       "settings? Installation with the models "
                                                                       "is done by install.bat."),
                                                          parent=parent):
                    self.ouvrir_reglages(2)
                fin(tr("ComfyUI not found: nothing was drawn."))
                return None
            # Le style du champ « Style commun » est celui de ChatGPT, en français : ComfyUI garde le sien
            a_faire = comfyui.plan_prompts(self.projet, demandes, reglages.comfyui_style, sujet)
            total = len(demandes)
            generer = comfyui.generer_illustrations
        else:
            a_faire = [forfait.Demande(d.cle, tr("scene {n}", n=d.index + 1), I.prompt_image(self.projet, d, style, sujet))
                       for d in demandes]
            total = len(a_faire)
            generer = forfait.generer_illustrations
        arret = threading.Event()
        file: queue.Queue = queue.Queue()

        def travail():
            try:
                file.put(("fini", generer(a_faire, dossier, reglages, lambda m: file.put(("etat", m)), arret)))
            except forfait.Arrete:
                file.put(("fini", ([], [tr("Generation stopped.")])))
            except Exception as e:  # noqa: BLE001
                file.put(("fini", ([], [tr("{name}: {error}", name=type(e).__name__, error=e)])))

        def lire():
            try:
                while True:
                    msg = file.get_nowait()
                    if msg[0] == "etat":
                        etat(msg[1])
                        continue
                    images, problemes = msg[1]
                    fin(self._rattacher_dessins(images, problemes, dossier, total, moteur))
                    return
            except queue.Empty:
                pass
            self.after(300, lire)

        threading.Thread(target=travail, daemon=True).start()
        etat(tr_n("Preparing {n} image…", "Preparing {n} images…", total, n=total))
        self.after(300, lire)
        return arret

    def _rattacher_dessins(self, images, problemes: list[str], dossier: Path, total: int,
                           moteur: str = "chatgpt") -> str:
        from . import illustrations as I
        texte = tr_n("{n} illustration drawn out of {total}.", "{n} illustrations drawn out of {total}.",
                     len(images), n=len(images), total=total)
        if images:
            res = I.charger(self.projet, images, dossier)
            self._marquer_modifie()
            self.enregistrer()
            self._rafraichir_tout()
            texte += tr(" Attached: scene(s) {scenes}.", scenes=", ".join(str(i + 1) for i, _ in sorted(res.associees)))
            problemes = res.remarques + problemes
        if problemes:
            texte += "\n• " + "\n• ".join(problemes)
            if not images:
                texte += tr("\n\nYou can still use the prompt to copy-paste into ChatGPT, then “Load the zip files…”, "
                            "or draw with ComfyUI." if moteur == "chatgpt" else
                            "\n\nYou can still use the prompt to copy-paste into ChatGPT, then “Load the zip files…”, "
                            "or draw with ChatGPT (subscription).")
        return texte

    def charger_illustrations(self, parent) -> str | None:
        """Demande les zip (ou images) et les rattache aux scènes ; renvoie le compte rendu."""
        from . import illustrations as I
        if self.chemin is None:
            messagebox.showinfo(TITRE_APP, tr("Save the project first: the images will be stored next to it."),
                                parent=parent)
            if not self.enregistrer_sous():
                return None
        if not any(s.illustration_cle for s in self.projet.scenes):
            messagebox.showinfo(TITRE_APP, tr("Prepare the illustrations prompt first: it tells the AI "
                                              "the name of each image."), parent=parent)
            return None
        fichiers = filedialog.askopenfilenames(parent=parent, title=tr("Zip or images returned by the AI"),
                                               filetypes=[(tr("Zip or images"), "*.zip *.png *.jpg *.jpeg *.webp")])
        if not fichiers:
            return None
        dossier = self.chemin.parent / f"{self.chemin.stem}_illustrations"
        try:
            res = I.charger(self.projet, list(fichiers), dossier)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITRE_APP, tr("Cannot read these files:\n\n{error}", error=e), parent=parent)
            return None
        if res.associees:
            self._marquer_modifie()
            self.enregistrer()
            self._rafraichir_tout()
        texte = (tr_n("{n} illustration attached: scene(s) {scenes}", "{n} illustrations attached: scene(s) {scenes}",
                      len(res.associees), n=len(res.associees),
                      scenes=", ".join(str(i + 1) for i, _ in sorted(res.associees)))) if res.associees else \
            tr("No image attached.")
        if res.remarques:
            texte += "\n• " + "\n• ".join(res.remarques)
        return texte

    def ouvrir_reglages(self, onglet: int = 0) -> None:
        FenetreReglages(self, onglet)

    def _ecouter_voix(self) -> None:
        if self.scene.audio and Path(self.scene.audio).exists():
            ouvrir_fichier(self.scene.audio)
        else:
            messagebox.showinfo(TITRE_APP, tr("This scene has no voice-over yet."))

    def _occupe(self, oui: bool) -> None:
        etat = "disabled" if oui else "normal"
        for b in (self.bouton_export, self.bouton_apercu, self.bouton_tts):
            b.configure(state=etat)
        self.bouton_annuler.configure(state="normal" if oui else "disabled")
        if not oui:
            self._arret = None

    def generer_voix(self, indices: list[int] | None = None, auto: bool = False) -> str | None:
        """Synthèse des narrations avec Qwen3-TTS, puis rattachement aux scènes.

        Sans `indices` : seules les voix manquantes ou dont la narration (ou la voix) a changé
        sont générées. Avec `indices` (bouton « Générer » d'une scène) : toujours regénérée.
        Avec `auto` (pilote automatique) : aucune question ; renvoie la raison si rien n'est lancé.
        """
        from . import tts
        if self._arret is not None:
            return tr("another task is in progress.")
        try:
            tts.verifier_reglages(self.reglages)
        except tts.ErreurTTS as e:
            if auto:
                return tr("not generated ({error})", error=e)
            if messagebox.askyesno(TITRE_APP, tr("{error}\n\nOpen the settings now?", error=e)):
                self.ouvrir_reglages(3)
            return
        tout = indices is None
        indices = list(range(len(self.projet.scenes))) if tout else indices
        avec_texte = [i for i in indices if self.projet.scenes[i].narration.strip()]
        if not avec_texte:
            if auto:
                return tr("no narration to read.")
            messagebox.showinfo(TITRE_APP, tr("No narration to read. Fill in the “Narration” field "
                                              "(or use the AI Assistant)."))
            return
        empreintes = {i: tts.empreinte(self.projet.scenes[i].narration, self.reglages, projet=self.projet) for i in avec_texte}
        if tout:
            def a_jour(i):
                sc = self.projet.scenes[i]
                return bool(sc.audio) and Path(sc.audio).exists() and sc.audio_empreinte == empreintes[i]
            a_faire = [i for i in avec_texte if not a_jour(i)]
            if not a_faire and auto:
                return tr("already up to date.")
            if not a_faire:
                if not messagebox.askyesno(TITRE_APP, tr("All voice-overs are up to date (no narration or "
                                                        "voice setting has changed).\n\nRegenerate them anyway?")):
                    return
                a_faire = avec_texte
            avec_texte = a_faire
        if self.chemin is None:
            messagebox.showinfo(TITRE_APP, tr("Save the project first: the voice-overs will be stored "
                                              "in a folder next to it."))
            if not self.enregistrer_sous():
                return
        dossier = self.chemin.parent / f"{self.chemin.stem}_voix"
        largeur = max(2, len(str(len(self.projet.scenes))))
        phrases = [tts.Phrase(self.projet.scenes[i].narration.strip(), str(dossier / f"{i + 1:0{largeur}d}.wav"), i)
                   for i in avec_texte]
        arret, reglages, total = threading.Event(), deepcopy(self.reglages), len(phrases)
        self._occupe(True)
        self._arret = arret
        self._tts_empreintes = empreintes
        self.barre.configure(value=0)
        self.label_etat.configure(text=tr("Qwen3-TTS: model already loaded, generating…") if tts.modele_charge()
                                  else tr("Starting Qwen3-TTS…"))

        def evenement(msg):
            if msg.get("etat") == "fait":
                self._file.put(("tts_fait", msg.get("cle"), msg.get("fichier"), msg.get("duree"), total))
            elif msg.get("etat") in ("chargement", "pret", "info"):
                self._file.put(("tts_info", msg.get("message", "")))
            elif msg.get("etat") == "termine":
                self._file.put(("tts_bilan", msg.get("duree_audio", 0), msg.get("secondes", 0)))

        def travail():
            try:
                faits = tts.generer(phrases, reglages, evenement, arret, projet=self.projet)
                self._file.put(("tts_fin", len(faits), str(dossier)))
            except tts.Annule:
                self._file.put(("tts_annule",))
            except Exception as e:  # noqa: BLE001
                self._file.put(("tts_erreur", str(e)))

        self._tts_faits = 0
        self._tts_bilan = ""
        threading.Thread(target=travail, daemon=True).start()
        return None

    def exporter_narrations(self) -> None:
        from .ia import exporter_narrations
        if not any(s.narration.strip() for s in self.projet.scenes):
            messagebox.showinfo(TITRE_APP, tr("No scene has a narration. Fill in the “Narration” field "
                                              "or use the AI Assistant."))
            return
        dossier = filedialog.askdirectory(title=tr("Folder where to write the narrations (01.txt, 02.txt…)"))
        if dossier:
            n = exporter_narrations(self.projet, dossier)
            self.label_etat.configure(text=tr_n("{n} narration written to {folder}", "{n} narrations written to {folder}",
                                                n, n=n, folder=dossier))
            if messagebox.askyesno(TITRE_APP, tr_n(
                    "{n} text file written, plus script_complet.txt.\n\nGenerate the voice-overs (01.wav, 02.wav…) "
                    "then use “Link a voice-over folder…”.\n\nOpen the folder?",
                    "{n} text files written, plus script_complet.txt.\n\nGenerate the voice-overs (01.wav, 02.wav…) "
                    "then use “Link a voice-over folder…”.\n\nOpen the folder?", n, n=n)):
                ouvrir_fichier(dossier)

    def associer_voix(self) -> None:
        from .ia import associer_voix
        dossier = filedialog.askdirectory(title=tr("Folder containing 01.wav, 02.wav…"))
        if not dossier:
            return
        trouves = associer_voix(self.projet, dossier)
        if not trouves:
            messagebox.showinfo(TITRE_APP, tr("No numbered audio file found (e.g. 01.wav, 02.mp3…)."))
            return
        self._marquer_modifie()
        self._rafraichir_tout()
        manquantes = [str(i) for i in range(1, len(self.projet.scenes) + 1) if not self.projet.scenes[i - 1].audio]
        msg = tr_n("{n} voice-over attached; the duration of these scenes now follows the voice.",
                   "{n} voice-overs attached; the duration of these scenes now follows the voice.",
                   len(trouves), n=len(trouves))
        if manquantes:
            msg += tr("\n\nScenes without voice-over: {scenes}", scenes=", ".join(manquantes))
        messagebox.showinfo(TITRE_APP, msg)

    def demo(self) -> None:
        if not self._confirmer_abandon():
            return
        dossier = filedialog.askdirectory(title=tr("Folder where to create the demonstration"))
        if not dossier:
            return
        from .demo import creer_demo
        self._charger(creer_demo(Path(dossier) / "demo-whiteboard"))

    def _quitter(self) -> None:
        if self._arret_illus is not None:
            self._arret_illus.set()
        if self._arret is not None:
            if not messagebox.askyesno(TITRE_APP, tr("An export is in progress. Quit anyway?")):
                return
            self._arret.set()
        if self._confirmer_abandon():
            self.destroy()

    # ----------------------------------------------------------- aperçu
    def _planifier_apercu(self, delai: int = 450) -> None:
        if self._apercu_job is not None:
            self.after_cancel(self._apercu_job)
        self._apercu_job = self.after(delai, self._lancer_apercu)

    def _lancer_apercu(self) -> None:
        self._apercu_job = None
        largeur = max(200, self.canvas.winfo_width() - 20)
        hauteur = max(120, self.canvas.winfo_height() - 20)
        ratio = self.projet.largeur / self.projet.hauteur
        largeur = int(min(largeur, hauteur * ratio))
        self._apercu_gen += 1
        gen, projet, scene = self._apercu_gen, deepcopy(self.projet), deepcopy(self.scene)

        def travail():
            from .rendu import image_finale
            try:
                img = image_finale(projet, scene, largeur=max(160, largeur))
                self._file.put(("apercu", gen, img))
            except Exception as e:  # noqa: BLE001
                self._file.put(("apercu_erreur", gen, str(e)))

        threading.Thread(target=travail, daemon=True).start()

    def _afficher_apercu(self, img) -> None:
        self._apercu_img = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        self.canvas.create_image(cw // 2, ch // 2, image=self._apercu_img, anchor="center")

    # ----------------------------------------------------------- rendu vidéo
    def apercu_anime(self) -> None:
        sortie = str(Path(tempfile.gettempdir()) / f"whiteboard_apercu_scene{self.index + 1}.mp4")
        self._demarrer_rendu(sortie, echelle=0.5, indices=[self.index], ouvrir=True)

    def regler_short(self) -> None:
        """Format vertical, rythme nerveux, coupes franches, sous-titres karaoké : les réglages d'un Short."""
        from .ia import regler_short
        regler_short(self.projet)
        self._marquer_modifie()
        self._rafraichir_tout()
        self.label_etat.configure(text=tr("Short settings applied: 1080 × 1920, fast pace, cuts, karaoke subtitles."))

    def exporter_miniature(self) -> None:
        """La miniature YouTube : la scène la plus parlante, avec le texte choc de l'IA (modifiable)."""
        from . import publication as P
        if not self.projet.scenes:
            return
        scene = P.scene_miniature(self.projet)
        if self.scene is not scene and messagebox.askyesno(
                TITRE_APP, tr("Use the selected scene ({index}) rather than the scene “{title}” "
                              "chosen automatically?", index=self.index + 1, title=scene.titre or scene.modele)):
            scene = self.scene
        defaut = self.projet.publication.get("texte_miniature") or scene.titre or ""
        texte = simpledialog.askstring(TITRE_APP, tr("Thumbnail text (2 to 4 words, readable when small):"),
                                       initialvalue=defaut, parent=self)
        if texte is None:
            return
        initial = (self.chemin.stem if self.chemin else "ma-video") + "_miniature.png"
        f = filedialog.asksaveasfilename(title=tr("Save the thumbnail"), defaultextension=".png",
                                         initialfile=initial,
                                         filetypes=[(tr("PNG image"), "*.png"), (tr("JPEG image"), "*.jpg")])
        if not f:
            return
        try:
            P.exporter_miniature(self.projet, scene, f, texte)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITRE_APP, tr("Cannot create the thumbnail:\n{error}", error=e))
            return
        self.label_etat.configure(text=tr("Thumbnail saved: {path}", path=f))
        if messagebox.askyesno(TITRE_APP, tr("Thumbnail created:\n{path}\n\nOpen it now?", path=f)):
            ouvrir_fichier(f)

    def fiche_publication(self) -> None:
        """Titres, description, hashtags, commentaire à épingler : à coller dans YouTube Studio."""
        from .publication import texte_publication
        fen = tk.Toplevel(self)
        fen.title(tr("Publication sheet"))
        fen.geometry("640x520")
        zone = tk.Text(fen, wrap="word", font=("Segoe UI", 10))
        zone.pack(fill="both", expand=True, padx=8, pady=8)
        zone.insert("1.0", texte_publication(self.projet))
        bas = ttk.Frame(fen, padding=(8, 0, 8, 8))
        bas.pack(fill="x")
        ttk.Label(bas, text=tr("The full sheet (with chapters) is written next to the MP4 at every export."),
                  foreground="#555").pack(side="left")

        def copier():
            self.clipboard_clear()
            self.clipboard_append(zone.get("1.0", "end").strip())
            fen.title(tr("Publication sheet — copied"))

        ttk.Button(bas, text=tr("Copy"), command=copier).pack(side="right")

    def exporter(self) -> None:
        initial = (self.chemin.stem if self.chemin else "ma-video") + ".mp4"
        f = filedialog.asksaveasfilename(title=tr("Export the video"), defaultextension=".mp4",
                                         initialfile=initial, filetypes=[(tr("MP4 video"), "*.mp4")])
        if f:
            self._demarrer_rendu(f, echelle=1.0, indices=None, ouvrir=False)

    def _demarrer_rendu(self, sortie: str, echelle: float, indices, ouvrir: bool, auto: bool = False) -> None:
        if self._arret is not None:
            return
        manquants = [s.image for s in self.projet.scenes if s.image and not Path(s.image).exists()]
        manquants += [s.audio for s in self.projet.scenes if s.audio and not Path(s.audio).exists()]
        if manquants and not auto:
            if not messagebox.askyesno(TITRE_APP, tr("Files not found (they will be ignored):\n\n{files}\n\n"
                                                    "Continue?", files="\n".join(manquants[:8]))):
                return
        arret, projet = threading.Event(), deepcopy(self.projet)
        self._occupe(True)
        self._arret = arret
        self.barre.configure(value=0)

        def progression(f, msg):
            self._file.put(("progression", f, msg))

        def travail():
            from .rendu import Annule, exporter
            try:
                exporter(projet, sortie, progression, arret, echelle=echelle, indices=indices)
                self._file.put(("fini", sortie, ouvrir))
            except Annule:
                self._file.put(("annule", sortie, None))
            except Exception as e:  # noqa: BLE001
                self._file.put(("erreur", str(e), None))

        threading.Thread(target=travail, daemon=True).start()

    def _annuler(self) -> None:
        if self._auto is not None:
            self._auto = []  # pas d'étape suivante après celle en cours
            self._auto_bilan.append(tr("Cancelled at your request."))
        if self._arret_illus is not None:
            self._arret_illus.set()
            self.label_etat.configure(text=tr("Cancelling: finishing the current image…"))
        if self._arret is not None:
            self._arret.set()
            self.label_etat.configure(text=tr("Cancelling…"))

    def _fin_rendu(self) -> None:
        self._occupe(False)

    def _lire_file(self) -> None:
        try:
            while True:
                msg = self._file.get_nowait()
                genre = msg[0]
                if genre == "apercu" and msg[1] == self._apercu_gen:
                    self._afficher_apercu(msg[2])
                elif genre == "apercu_erreur" and msg[1] == self._apercu_gen:
                    self.canvas.delete("all")
                    self.canvas.create_text(20, 20, anchor="nw", text=tr("Preview impossible:\n{error}", error=msg[2]),
                                            fill="#a00", width=max(200, self.canvas.winfo_width() - 40))
                elif genre == "progression":
                    self.barre.configure(value=msg[1])
                    self.label_etat.configure(text=msg[2])
                elif genre == "fini" and self._auto is not None:
                    self._fin_rendu()
                    self.barre.configure(value=1.0)
                    miniature = False
                    try:
                        from . import publication as P
                        png = Path(msg[1]).with_name(Path(msg[1]).stem + "_miniature.png")
                        P.exporter_miniature(self.projet, P.scene_miniature(self.projet), str(png))
                        miniature = True
                    except Exception:  # noqa: BLE001
                        pass
                    self._auto_suivante(tr("Video: {path} (with the publication sheet) and its thumbnail.",
                                          path=msg[1]) if miniature
                                        else tr("Video: {path} (with the publication sheet).", path=msg[1]))
                elif genre == "fini":
                    self._fin_rendu()
                    self.barre.configure(value=1.0)
                    self.label_etat.configure(text=tr("Video ready: {path}", path=msg[1]))
                    if msg[2]:
                        ouvrir_fichier(msg[1])
                    elif messagebox.askyesno(TITRE_APP, tr("Video created:\n{path}\n\nNext to it: the publication sheet "
                                                           "(_publication.txt) and the subtitles (.srt).\n\n"
                                                           "Open it now?", path=msg[1]) if self.projet.sous_titres
                                             else tr("Video created:\n{path}\n\nNext to it: the publication sheet "
                                                     "(_publication.txt).\n\nOpen it now?", path=msg[1])):
                        ouvrir_fichier(msg[1])
                elif genre == "annule":
                    self._fin_rendu()
                    self.barre.configure(value=0)
                    self.label_etat.configure(text=tr("Export cancelled."))
                    try:
                        Path(msg[1]).unlink(missing_ok=True)
                    except OSError:
                        pass
                    self._auto_arreter(tr("Video: export cancelled."))
                elif genre == "tts_info":
                    self.label_etat.configure(text=msg[1])
                elif genre == "tts_fait":
                    _, i, fichier, duree, total = msg
                    self._tts_faits += 1
                    if i is not None and 0 <= i < len(self.projet.scenes):
                        sc = self.projet.scenes[i]
                        sc.audio, sc.caler_sur_audio = fichier, True
                        sc.audio_empreinte = getattr(self, "_tts_empreintes", {}).get(i, "")
                        self._marquer_modifie()
                        if i == self.index:
                            self._charger_scene()
                        sel = self.index
                        self._rafraichir_liste()
                        self.index = sel
                    self.barre.configure(value=self._tts_faits / max(1, total))
                    self.label_etat.configure(text=tr("Voice-over {done}/{total} generated (scene {scene}, {duree} s)",
                                                      done=self._tts_faits, total=total,
                                                      scene=(i or 0) + 1, duree=duree))
                elif genre == "tts_bilan":
                    duree_audio, secondes = msg[1], msg[2]
                    if secondes:
                        self._tts_bilan = tr(" ({voice} s of voice in {elapsed} s, ×{ratio} real time)",
                                             voice=f"{duree_audio:.0f}", elapsed=f"{secondes:.0f}",
                                             ratio=f"{duree_audio / secondes:.1f}")
                elif genre == "tts_fin":
                    self._occupe(False)
                    self.barre.configure(value=1.0)
                    if self.chemin is not None:
                        self.enregistrer()
                    self.label_etat.configure(text=tr_n("{n} voice-over generated{details} — project saved.",
                                                        "{n} voice-overs generated{details} — project saved.",
                                                        msg[1], n=msg[1], details=self._tts_bilan))
                    if self._auto is not None:
                        self._auto_suivante(tr_n("Voice-over: {n} generated{details}.",
                                                 "Voice-overs: {n} generated{details}.", msg[1], n=msg[1],
                                                 details=self._tts_bilan))
                elif genre == "tts_annule":
                    self._occupe(False)
                    self.label_etat.configure(text=tr_n("Speech synthesis stopped ({n} voice generated).",
                                                        "Speech synthesis stopped ({n} voices generated).",
                                                        self._tts_faits, n=self._tts_faits))
                    self._auto_arreter(tr_n("Voice-over: stopped ({n} generated).", "Voice-overs: stopped ({n} generated).",
                                            self._tts_faits, n=self._tts_faits))
                elif genre == "tts_erreur":
                    self._occupe(False)
                    self.label_etat.configure(text=tr("Speech synthesis error."))
                    if self._auto is not None:  # la vidéo se fait quand même, sans les voix manquantes
                        self._auto_suivante(tr("Voice-over: error ({error}).", error=msg[1][:300]))
                    else:
                        messagebox.showerror(TITRE_APP, msg[1])
                elif genre == "erreur":
                    self._fin_rendu()
                    self.label_etat.configure(text=tr("Error during the export."))
                    if self._auto is not None:
                        self._auto_arreter(tr("Video: failed ({error}).", error=msg[1][:300]))
                    else:
                        messagebox.showerror(TITRE_APP, tr("The export failed:\n\n{error}", error=msg[1]))
        except queue.Empty:
            pass
        self.after(100, self._lire_file)


class AssistantIA(tk.Toplevel):
    """Texte → prompt pour une IA → réponse collée → scènes."""

    def __init__(self, app: Application):
        super().__init__(app)
        self.app = app
        self.title(tr("AI Assistant: from text to video"))
        self.transient(app)
        self.geometry("1160x920")
        self.minsize(700, 600)
        cadre = ttk.Frame(self, padding=12)
        cadre.pack(fill="both", expand=True)
        cadre.columnconfigure(0, weight=1)

        ttk.Label(cadre, text=tr("1. Your text (article, script, notes…)"), style="Titre.TLabel").grid(
            row=0, column=0, sticky="w")
        ttk.Button(cadre, text=tr("Open a text file…"), command=self._ouvrir).grid(row=0, column=1, sticky="e")
        self.t_source = tk.Text(cadre, height=10, wrap="word", font=("Segoe UI", 10), undo=True)
        self.t_source.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=4)
        zone_opts = ttk.Frame(cadre)
        zone_opts.grid(row=2, column=0, columnspan=2, sticky="ew")
        opts = ttk.Frame(zone_opts)
        opts.pack(fill="x")
        ttk.Label(opts, text=tr("Target length (min)")).pack(side="left")
        self.v_duree = tk.DoubleVar(value=3)
        self.spin_duree = ttk.Spinbox(opts, from_=0.25, to=30, increment=0.25, width=5, textvariable=self.v_duree)
        self.spin_duree.pack(side="left", padx=6)
        self.v_short = tk.BooleanVar(value=app.projet.hauteur > app.projet.largeur)
        ttk.Checkbutton(opts, text=tr("Short (vertical, < 1 min)"), variable=self.v_short,
                        command=self._basculer_short).pack(side="left", padx=(6, 0))
        self._duree_normale = 3.0
        if self.v_short.get():
            self.v_duree.set(0.75)
        self.v_defil = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text=tr("Scrolling text (no AI)"), variable=self.v_defil,
                        command=self._basculer_defil).pack(side="left", padx=(10, 0))
        ttk.Label(opts, text=tr("Audience and tone")).pack(side="left", padx=(12, 0))
        self.v_ton = tk.StringVar(value=tr("curious general audience, clear and warm tone"))
        ttk.Entry(opts, textvariable=self.v_ton).pack(side="left", fill="x", expand=True, padx=6)

        ttk.Label(cadre, text=tr("2. Give the prompt to an AI"), style="Titre.TLabel").grid(
            row=3, column=0, sticky="w", pady=(14, 0))
        etape2 = ttk.Frame(cadre)
        etape2.grid(row=4, column=0, columnspan=2, sticky="ew", pady=4)
        ttk.Button(etape2, text=tr("Copy the prompt"), command=self._copier).pack(side="left")
        ttk.Button(etape2, text=tr("Save the prompt…"), command=self._enregistrer).pack(side="left", padx=6)
        self.lbl_copie = ttk.Label(etape2, text=tr("Paste it into Claude, ChatGPT, Mistral or your local model."),
                                   foreground="#555")
        self.lbl_copie.pack(side="left", padx=6)

        ollama = ttk.Frame(cadre)
        ollama.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 0))
        ttk.Label(ollama, text=tr("… or directly:")).pack(side="left")
        self.b_claude = ttk.Button(ollama, text=tr("Generate with Claude (subscription)"), command=self._claude)
        self.b_claude.pack(side="left", padx=6)
        ttk.Label(ollama, text=tr("or Ollama")).pack(side="left", padx=(6, 0))
        self.v_modele = tk.StringVar(value=app.reglages.ollama_modele)
        self.combo_modele = ttk.Combobox(ollama, textvariable=self.v_modele, width=26)
        self.combo_modele.pack(side="left", padx=6)
        self.b_ollama = ttk.Button(ollama, text=tr("Generate"), command=self._ollama)
        self.b_ollama.pack(side="left")
        self.b_stop = ttk.Button(ollama, text=tr("Stop"), command=self._arreter, state="disabled")
        self.b_stop.pack(side="left", padx=4)
        self.b_auto = ttk.Button(ollama, text=tr("▶ Automate everything"), style="Grand.TButton", command=self._tout_auto)
        self.b_auto.pack(side="right")
        self.lbl_ollama = ttk.Label(cadre, text=tr("Claude, via Claude Code connected to your subscription, "
                                    "generally gives the best breakdown, with no copy-paste and no API key."),
                                    foreground="#555")
        self.lbl_ollama.grid(row=6, column=0, columnspan=2, sticky="w")
        self.lbl_defil = ttk.Label(zone_opts, foreground="#1a5fb4", wraplength=820, justify="left",
                                   text=tr("Scrolling text: no need for the AI or for steps 2 and 3. The text, of "
                                        "any length, is cut into passages of about 30 seconds (without cutting sentences); "
                                        "each one is displayed large and scrolls while the voice-over reads it. "
                                        "Click directly on “Create the scenes”."))
        self._arret_ollama: threading.Event | None = None
        self._file_ollama: queue.Queue = queue.Queue()
        threading.Thread(target=self._charger_modeles, daemon=True).start()
        self.after(150, self._lire_ollama)

        ttk.Label(cadre, text=tr("3. Paste the AI's answer here"), style="Titre.TLabel").grid(
            row=7, column=0, sticky="w", pady=(14, 0))
        ttk.Button(cadre, text=tr("Paste"), command=self._coller).grid(row=7, column=1, sticky="e", pady=(14, 0))
        self.t_reponse = tk.Text(cadre, height=10, wrap="word", font=("Consolas", 9), undo=True)
        self.t_reponse.grid(row=8, column=0, columnspan=2, sticky="nsew", pady=4)
        cadre.rowconfigure(1, weight=1)
        cadre.rowconfigure(8, weight=1)

        bas = ttk.Frame(cadre)
        bas.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.v_remplacer = tk.BooleanVar(value=True)
        ttk.Radiobutton(bas, text=tr("Replace the current scenes"), variable=self.v_remplacer, value=True).pack(side="left")
        ttk.Radiobutton(bas, text=tr("Add at the end"), variable=self.v_remplacer, value=False).pack(side="left", padx=10)
        ttk.Button(bas, text=tr("Create the scenes"), style="Grand.TButton", command=self._creer).pack(side="right", padx=6)
        self.v_auto_video = tk.BooleanVar(value=app.reglages.auto_video)
        self.v_voix_auto = tk.BooleanVar(value=app.reglages.voix_auto)
        self.v_auto_illus = tk.BooleanVar(value=app.reglages.auto_illustrations)
        for texte, var in ((tr("video"), self.v_auto_video), (tr("voice-over"), self.v_voix_auto),
                           (tr("illustrations"), self.v_auto_illus)):
            ttk.Checkbutton(bas, text=texte, variable=var, command=self._memoriser_voix_auto).pack(side="right")
        ttk.Label(bas, text=tr("then, all by itself:")).pack(side="right", padx=(0, 4))
        self._auto_apres = False

        # --- 4. Illustrations sur mesure (facultatif) ---------------------------
        ttk.Label(cadre, text=tr("4. Custom illustrations (optional): a second prompt, for an image AI"),
                  style="Titre.TLabel").grid(row=10, column=0, columnspan=2, sticky="w", pady=(14, 0))
        illus = ttk.Frame(cadre)
        illus.grid(row=11, column=0, columnspan=2, sticky="ew", pady=4)
        self.b_illus = ttk.Button(illus, text=tr("Copy the illustrations prompt"), command=self._copier_illus,
                                  state="disabled")
        self.b_illus.pack(side="left")
        self.v_lot_illus = tk.StringVar()
        self.combo_illus = ttk.Combobox(illus, textvariable=self.v_lot_illus, state="disabled", width=22)
        self.combo_illus.pack(side="left", padx=6)
        self.combo_illus.bind("<<ComboboxSelected>>", lambda e: self._copier_illus(nouveau=False))
        self.b_zip = ttk.Button(illus, text=tr("Load the zip files…"), command=self._charger_illus, state="disabled")
        self.b_zip.pack(side="left")
        self.b_dessin = ttk.Button(illus, text=libelle_dessin(app.reglages.moteur_images), command=self._dessiner,
                                   state="disabled")
        self.b_dessin.pack(side="left", padx=(6, 0))
        choix_moteur(illus, app, lambda m: self._arret_dessin is None and self.b_dessin.configure(
            text=libelle_dessin(m))).pack(side="left", padx=(4, 0))
        ttk.Button(illus, text=tr("Close"), command=self._fermer).pack(side="right")
        # Deuxième ligne : la ligne du dessus est pleine (en anglais et en espagnol, les libellés sont plus longs)
        illus2 = ttk.Frame(cadre)
        illus2.grid(row=12, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        self.b_choisir = ttk.Button(illus2, text=tr("Choose the scenes…"), command=self.app.illustrations_ia,
                                    state="disabled")
        self.b_choisir.pack(side="left")
        self.lbl_illus = ttk.Label(cadre, foreground="#555", wraplength=820, justify="left",
                                   text=tr("Available once the scenes are created. “Draw” generates and attaches "
                                        "the images all by itself: ChatGPT (Codex, your subscription) or ComfyUI "
                                        "(locally, on your graphics card); otherwise, copy the prompt batch by batch "
                                        "into ChatGPT and load the zip file returned."))
        self.lbl_illus.grid(row=13, column=0, columnspan=2, sticky="w")
        self._prompts_illus: list[str] = []
        self._arret_dessin: threading.Event | None = None
        if any(s.titre or s.texte or s.image for s in app.projet.scenes):
            self._activer_illus()
        self.bind("<Escape>", lambda e: self._fermer())
        self.protocol("WM_DELETE_WINDOW", self._fermer)
        self.t_source.focus_set()

    # --- Ollama ---------------------------------------------------------------
    def _charger_modeles(self):
        from .ollama import ErreurOllama, lister_modeles
        try:
            self._file_ollama.put(("modeles", lister_modeles(self.app.reglages.ollama_url)))
        except ErreurOllama as e:
            self._file_ollama.put(("indisponible", str(e)))

    def _ollama(self):
        from .ollama import Arrete, ErreurOllama, generer
        prompt = self._prompt()
        if not prompt or self._arret_ollama is not None:
            return
        modele = self.v_modele.get().strip()
        if not modele:
            messagebox.showinfo(TITRE_APP, tr("Choose an Ollama model from the list."), parent=self)
            return
        if modele != self.app.reglages.ollama_modele:
            self.app.reglages.ollama_modele = modele
            self.app.reglages.enregistrer()
        reglages = deepcopy(self.app.reglages)
        from . import tts
        if tts.modele_charge():  # la mémoire vidéo va au modèle de rédaction
            tts.liberer()
        self._arret_ollama = arret = threading.Event()
        self.b_ollama.configure(state="disabled")
        self.b_stop.configure(state="normal")
        self.t_reponse.delete("1.0", "end")
        self.lbl_ollama.configure(text=tr("Sending the prompt to {model}… (loading the model may take a "
                                       "while)", model=modele))

        def progression(texte, stats):
            self._file_ollama.put(("partiel", texte, stats))

        def travail():
            try:
                self._file_ollama.put(("fini", generer(prompt, reglages, progression, arret)))
            except Arrete:
                self._file_ollama.put(("arrete",))
            except ErreurOllama as e:
                self._file_ollama.put(("erreur", str(e)))
            except Exception as e:  # noqa: BLE001
                self._file_ollama.put(("erreur", tr("{type}: {message}", type=type(e).__name__, message=e)))

        threading.Thread(target=travail, daemon=True).start()

    def _claude(self):
        from .forfait import Arrete, ErreurForfait, generer_claude
        prompt = self._prompt()
        if not prompt or self._arret_ollama is not None:
            return
        reglages = deepcopy(self.app.reglages)
        self._arret_ollama = arret = threading.Event()
        self.b_ollama.configure(state="disabled")
        self.b_claude.configure(state="disabled")
        self.b_stop.configure(state="normal")
        self.t_reponse.delete("1.0", "end")
        self.lbl_ollama.configure(text=tr("Sending the prompt to Claude Code…"))

        def attente(secondes):
            self._file_ollama.put(("attente", tr("Claude is writing the script… {sec} s (usually one to three "
                                              "minutes in general)", sec=int(secondes))))

        def travail():
            try:
                self._file_ollama.put(("fini", generer_claude(prompt, reglages, attente, arret)))
            except Arrete:
                self._file_ollama.put(("arrete",))
            except ErreurForfait as e:
                self._file_ollama.put(("erreur", str(e)))
            except Exception as e:  # noqa: BLE001
                self._file_ollama.put(("erreur", tr("{type}: {message}", type=type(e).__name__, message=e)))

        threading.Thread(target=travail, daemon=True).start()

    def _arreter(self):
        if self._arret_ollama is not None:
            self._arret_ollama.set()

    def _fermer(self):
        self._arreter()
        self.destroy()  # un dessin en cours continue : son compte rendu s'affichera à la fin

    def _lire_ollama(self):
        if not self.winfo_exists():
            return
        dernier = None
        try:
            while True:
                msg = self._file_ollama.get_nowait()
                if msg[0] == "partiel":
                    dernier = msg  # on n'affiche que le plus récent
                    continue
                if msg[0] == "modeles":
                    self.combo_modele.configure(values=msg[1])
                    if not self.v_modele.get() and msg[1]:
                        self.v_modele.set(msg[1][0])
                elif msg[0] == "indisponible":
                    if self._arret_ollama is None:
                        self.lbl_ollama.configure(text=tr("Ollama unavailable: {message}", message=msg[1]))
                elif msg[0] == "attente":
                    if self._arret_ollama is not None:
                        self.lbl_ollama.configure(text=msg[1])
                elif msg[0] in ("fini", "arrete", "erreur"):
                    self._arret_ollama = None
                    self.b_ollama.configure(state="normal")
                    self.b_claude.configure(state="normal")
                    self.b_stop.configure(state="disabled")
                    auto, self._auto_apres = self._auto_apres, False
                    if msg[0] == "fini":
                        self.t_reponse.delete("1.0", "end")
                        self.t_reponse.insert("1.0", msg[1])
                        self.lbl_ollama.configure(text=tr("Answer received: check it if needed, then “Create the scenes”."))
                        if auto:
                            self.after(50, self._creer)
                    elif msg[0] == "arrete":
                        self.lbl_ollama.configure(text=tr("Generation stopped."))
                    else:
                        self.lbl_ollama.configure(text=tr("Error: nothing was generated."))
                        messagebox.showerror(TITRE_APP, msg[1], parent=self)
        except queue.Empty:
            pass
        if dernier is not None and self._arret_ollama is not None:
            _, texte, stats = dernier
            self.t_reponse.delete("1.0", "end")
            self.t_reponse.insert("1.0", texte)
            self.t_reponse.see("end")
            if stats.reflexion and not texte:
                etat = tr("the model is thinking…")
            else:
                etat = tr_n("{n} character received", "{n} characters received", stats.caracteres, n=stats.caracteres)
            vitesse = tr(" · {rate} tokens/s", rate=f"{stats.jetons_par_seconde:.1f}") if stats.secondes > 1 else ""
            self.lbl_ollama.configure(text=tr("Generating: {state}{speed}", state=etat, speed=vitesse))
        self.after(200, self._lire_ollama)

    def _prompt(self) -> str | None:
        from .ia import construire_prompt
        texte = self.t_source.get("1.0", "end-1c").strip()
        if not texte:
            messagebox.showinfo(TITRE_APP, tr("Paste your text in area 1 first."), parent=self)
            return None
        try:
            duree = float(self.v_duree.get())
        except (tk.TclError, ValueError):
            duree = 3
        # langue du projet où les scènes seront ajoutées (None tant que le projet n'en porte pas : celle de l'interface)
        return construire_prompt(texte, duree, self.v_ton.get(), short=bool(self.v_short.get()),
                                 langue=self.app.projet.langue)

    def _basculer_defil(self):
        if self.v_defil.get():
            self.lbl_defil.pack(anchor="w", pady=(4, 0))
            self.spin_duree.configure(state="disabled")
        else:
            self.lbl_defil.pack_forget()
            self.spin_duree.configure(state="normal")

    def _basculer_short(self):
        try:
            duree = float(self.v_duree.get())
        except (tk.TclError, ValueError):
            duree = 3.0
        if self.v_short.get():
            self._duree_normale = duree
            self.v_duree.set(0.75)
        else:
            self.v_duree.set(self._duree_normale if self._duree_normale > 1 else 3.0)

    def _ouvrir(self):
        f = filedialog.askopenfilename(parent=self, title=tr("Source text"),
                                       filetypes=[(tr("Text"), "*.txt *.md"), (tr("All files"), "*.*")])
        if f:
            self.t_source.delete("1.0", "end")
            self.t_source.insert("1.0", Path(f).read_text(encoding="utf-8", errors="replace"))

    def _copier(self):
        prompt = self._prompt()
        if prompt:
            self.clipboard_clear()
            self.clipboard_append(prompt)
            self.lbl_copie.configure(text=tr_n("Prompt copied ({n} character). Paste it into the AI.",
                                                           "Prompt copied ({n} characters). Paste it into the AI.",
                                                           len(prompt), n=f"{len(prompt):,}".replace(",", " ")))

    def _enregistrer(self):
        prompt = self._prompt()
        if not prompt:
            return
        f = filedialog.asksaveasfilename(parent=self, title=tr("Save the prompt"), defaultextension=".txt",
                                         initialfile="prompt_video.txt", filetypes=[(tr("Text"), "*.txt *.md")])
        if f:
            Path(f).write_text(prompt, encoding="utf-8")
            self.lbl_copie.configure(text=tr("Prompt saved: {name}", name=Path(f).name))

    def _coller(self):
        try:
            contenu = self.clipboard_get()
        except tk.TclError:
            return
        self.t_reponse.delete("1.0", "end")
        self.t_reponse.insert("1.0", contenu)

    def _creer(self):
        if self.v_defil.get():
            texte = self.t_source.get("1.0", "end-1c").strip()
            if not texte:
                messagebox.showinfo(TITRE_APP, tr("Paste your text in area 1 first."), parent=self)
                return
            etapes = [e for e in self._etapes() if e != "illustrations"]  # pas d'images en texte défilant
            if self.app.appliquer_texte_defilant(texte, bool(self.v_remplacer.get()), short=bool(self.v_short.get()),
                                                 auto=etapes or None):
                self._fermer()
            return
        reponse = self.t_reponse.get("1.0", "end-1c").strip()
        if not reponse:
            messagebox.showinfo(TITRE_APP, tr("Paste the AI's answer in area 3."), parent=self)
            return
        etapes = self._etapes()
        if etapes:  # la suite s'enchaîne toute seule dans la fenêtre principale
            if self.app.appliquer_ia(reponse, bool(self.v_remplacer.get()), short=bool(self.v_short.get()),
                                     auto=etapes):
                self._fermer()
            return
        if self.app.appliquer_ia(reponse, bool(self.v_remplacer.get()), short=bool(self.v_short.get())):
            self._prompts_illus = []
            self._activer_illus()
            self.lbl_illus.configure(text=tr("Scenes created. For custom images: “Draw” (ChatGPT or ComfyUI), or "
                                          "else “Copy the illustrations prompt”, paste it into ChatGPT, then "
                                          "“Load the zip files”. Otherwise, simply close this window."))
            self.lift()

    def _memoriser_voix_auto(self):
        self.app.reglages.voix_auto = bool(self.v_voix_auto.get())
        self.app.reglages.auto_illustrations = bool(self.v_auto_illus.get())
        self.app.reglages.auto_video = bool(self.v_auto_video.get())
        self.app.reglages.enregistrer()

    def _etapes(self) -> list[str]:
        return [e for e, v in (("illustrations", self.v_auto_illus), ("voix", self.v_voix_auto),
                               ("video", self.v_auto_video)) if v.get()]

    def _tout_auto(self):
        """Du texte à la vidéo : scénario, scènes, puis les étapes cochées, sans aucune question."""
        from .forfait import trouver
        if self._arret_ollama is not None:
            return
        if not self.t_source.get("1.0", "end-1c").strip():
            messagebox.showinfo(TITRE_APP, tr("Paste your text in area 1 first."), parent=self)
            return
        if not self._etapes():  # « Tout automatiser » : toutes les étapes, même décochées
            for v in (self.v_auto_illus, self.v_voix_auto, self.v_auto_video):
                v.set(True)
            self._memoriser_voix_auto()
        if self.v_defil.get():
            self._creer()
            return
        self._auto_apres = True
        if trouver("claude", self.app.reglages.claude_commande):
            self._claude()
        elif self.v_modele.get().strip():
            self._ollama()
        if self._arret_ollama is None:  # rien n'est parti (prompt vide…)
            self._auto_apres = False
            return
        else:
            self._auto_apres = False
            messagebox.showinfo(TITRE_APP, tr("To automate everything, Claude Code is required (rerun install.bat) or "
                                "an Ollama model chosen from the list."), parent=self)
            return
        self.lbl_ollama.configure(text=tr("Autopilot: the script is being written, the rest will follow "
                                       "on its own."))

    # --- illustrations ------------------------------------------------------
    def _activer_illus(self):
        for b in (self.b_illus, self.b_zip, self.b_choisir, self.b_dessin):
            b.configure(state="normal")

    def _dessiner(self):
        from .illustrations import illustrable
        if self._arret_dessin is not None:  # second clic : arrêter
            self._arret_dessin.set()
            self.b_dessin.configure(state="disabled")
            self.lbl_illus.configure(text=tr("Stop requested: finishing the current image…"))
            return
        if not any(illustrable(s) for s in self.app.projet.scenes):
            messagebox.showinfo(TITRE_APP, tr("No scene can receive an illustration (scenes must be "
                                "“Image and text”, “Chapter title”, “Bullet list” or “Key figure”)."), parent=self)
            return

        def etat(texte):
            if self.winfo_exists():
                self.lbl_illus.configure(text=texte)

        def fin(texte):
            self._arret_dessin = None
            if self.winfo_exists():
                self.b_dessin.configure(text=libelle_dessin(self.app.reglages.moteur_images), state="normal")
                self.lbl_illus.configure(text=texte)
            else:
                messagebox.showinfo(TITRE_APP, texte)

        self._arret_dessin = self.app.dessiner_illustrations(self, etat, fin)
        if self._arret_dessin is not None:
            self.b_dessin.configure(text=tr("Stop drawing"))

    def _copier_illus(self, nouveau: bool = True):
        from .illustrations import illustrable
        if nouveau or not self._prompts_illus:
            if not any(illustrable(s) for s in self.app.projet.scenes):
                messagebox.showinfo(TITRE_APP, tr("No scene can receive an illustration (scenes must be "
                                    "“Image and text”, “Chapter title”, “Bullet list” or “Key figure”)."), parent=self)
                return
            self._prompts_illus = self.app.preparer_illustrations()
            if not self._prompts_illus:
                self.lbl_illus.configure(text=tr("No scene suggested automatically: use “Choose the scenes…”."))
                return
            n = len(self._prompts_illus)
            self.combo_illus.configure(values=[tr("Batch {k} of {n}", k=k + 1, n=n) for k in range(n)], state="readonly")
            self.combo_illus.current(0)
        k = max(0, self.combo_illus.current())
        self.clipboard_clear()
        self.clipboard_append(self._prompts_illus[k])
        nb = sum(1 for s in self.app.projet.scenes if s.illustration_cle)
        total = len(self._prompts_illus)
        if total > 1:
            texte = tr_n(
                "Illustrations prompt copied (batch {k} of {n}, {nb} image in total): paste it into ChatGPT. "
                "Then choose the next batch from the list. “Choose the scenes…” adds or removes some.",
                "Illustrations prompt copied (batch {k} of {n}, {nb} images in total): paste it into ChatGPT. "
                "Then choose the next batch from the list. “Choose the scenes…” adds or removes some.",
                nb, k=k + 1, n=total, nb=nb)
        else:
            texte = tr_n(
                "Illustrations prompt copied (batch {k} of {n}, {nb} image in total): paste it into ChatGPT. "
                "“Choose the scenes…” adds or removes some.",
                "Illustrations prompt copied (batch {k} of {n}, {nb} images in total): paste it into ChatGPT. "
                "“Choose the scenes…” adds or removes some.",
                nb, k=k + 1, n=total, nb=nb)
        self.lbl_illus.configure(text=texte)

    def _charger_illus(self):
        texte = self.app.charger_illustrations(self)
        if texte is not None:
            self.lbl_illus.configure(text=texte)


class FenetreIllustrations(tk.Toplevel):
    """Prompt des illustrations (distinct du prompt de scénario) puis chargement des zip obtenus."""

    def __init__(self, app: Application):
        from . import illustrations as I
        super().__init__(app)
        self.app, self.I = app, I
        self.title(tr("Custom illustrations (ChatGPT, ComfyUI…)"))
        self.transient(app)
        self.geometry("940x920")
        self.minsize(780, 680)
        cadre = ttk.Frame(self, padding=12)
        cadre.pack(fill="both", expand=True)
        cadre.columnconfigure(0, weight=1)

        ttk.Label(cadre, text=tr("1. Scenes to illustrate"), style="Titre.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(cadre, foreground="#555", wraplength=900, justify="left",
                  text=tr("Tick the scenes that deserve a custom image. The idea is optional: when "
                       "empty, the image AI imagines the illustration itself from the text and from "
                       "the voice-over of the scene, both of which are in the prompt.")
                 ).grid(row=1, column=0, sticky="w")
        zone = ttk.Frame(cadre)
        zone.grid(row=2, column=0, sticky="nsew", pady=4)
        cadre.rowconfigure(2, weight=1)
        canvas = tk.Canvas(zone, highlightthickness=0, height=200)
        defil = ttk.Scrollbar(zone, orient="vertical", command=canvas.yview)
        self.liste = ttk.Frame(canvas)
        self.liste.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        fen = canvas.create_window((0, 0), window=self.liste, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(fen, width=e.width))
        canvas.configure(yscrollcommand=defil.set)
        canvas.pack(side="left", fill="both", expand=True)
        defil.pack(side="right", fill="y")
        self.liste.columnconfigure(3, weight=1)
        ttk.Label(self.liste, text=tr("Scene"), foreground="#555").grid(row=0, column=1, sticky="w")
        ttk.Label(self.liste, text=tr("Imposed idea (optional)"), foreground="#555").grid(row=0, column=3, sticky="w",
                                                                                         padx=4)
        self.lignes: dict[int, tuple[tk.BooleanVar, tk.StringVar]] = {}
        r = 1
        for i, sc in enumerate(app.projet.scenes):
            if not I.illustrable(sc):
                continue
            v_coche = tk.BooleanVar(value=I.coche_par_defaut(sc))
            v_desc = tk.StringVar(value=sc.illustration)
            nom = sc.titre or sc.texte.split("\n")[0] or tr("(untitled)")
            ttk.Checkbutton(self.liste, variable=v_coche).grid(row=r, column=0, sticky="nw", pady=2)
            ttk.Label(self.liste, text=tr("{n}. {name}", n=i + 1, name=nom[:26])).grid(row=r, column=1, sticky="nw", pady=2)
            ttk.Label(self.liste, text=tr(I.LIBELLES_MODELES_PROMPT.get(sc.modele, ""), self.app.projet.langue),
                  foreground="#888").grid(
                row=r, column=2, sticky="nw", padx=6, pady=2)
            ttk.Entry(self.liste, textvariable=v_desc).grid(row=r, column=3, sticky="ew", pady=2, padx=(4, 6))
            charge = sc.illustration_cle and Path(sc.image).stem == sc.illustration_cle
            ttk.Label(self.liste, text=tr("✓ image loaded") if charge else "", foreground="#2e7d32").grid(
                row=r, column=4, sticky="nw")
            self.lignes[i] = (v_coche, v_desc)
            r += 1
        boutons = ttk.Frame(cadre)
        boutons.grid(row=3, column=0, sticky="w")
        ttk.Button(boutons, text=tr("Tick all"), command=lambda: self._cocher(True)).pack(side="left")
        ttk.Button(boutons, text=tr("Untick all"), command=lambda: self._cocher(False)).pack(side="left", padx=4)

        reglages = ttk.Frame(cadre)
        reglages.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        reglages.columnconfigure(1, weight=1)
        ttk.Label(reglages, text=tr("Video subject")).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.v_sujet = tk.StringVar(value=I.sujet_par_defaut(app.projet))
        ttk.Entry(reglages, textvariable=self.v_sujet).grid(row=0, column=1, sticky="ew")
        ttk.Label(reglages, text=tr("Shared style")).grid(row=1, column=0, sticky="nw", padx=(0, 8), pady=(6, 0))
        self.t_style = tk.Text(reglages, height=3, wrap="word", font=("Segoe UI", 9))
        self.t_style.insert("1.0", app.reglages.style_illustrations or I.STYLE_PAR_DEFAUT)
        self.t_style.grid(row=1, column=1, sticky="ew", pady=(6, 0))

        ttk.Label(cadre, text=tr("2. The illustrations prompt (one batch of 10 images at most)"),
                  style="Titre.TLabel").grid(row=5, column=0, sticky="w", pady=(10, 0))
        etape2 = ttk.Frame(cadre)
        etape2.grid(row=6, column=0, sticky="ew", pady=4)
        ttk.Button(etape2, text=tr("Prepare the prompt"), command=self._preparer).pack(side="left")
        self.v_lot = tk.StringVar()
        self.combo_lot = ttk.Combobox(etape2, textvariable=self.v_lot, state="readonly", width=24)
        self.combo_lot.pack(side="left", padx=6)
        self.combo_lot.bind("<<ComboboxSelected>>", lambda e: self._afficher_lot())
        self.b_copier = ttk.Button(etape2, text=tr("Copy this batch"), command=self._copier, state="disabled")
        self.b_copier.pack(side="left")
        self.b_enreg = ttk.Button(etape2, text=tr("Save…"), command=self._enregistrer, state="disabled")
        self.b_enreg.pack(side="left", padx=6)
        auto = ttk.Frame(cadre)
        auto.grid(row=12, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(auto, text=tr("Without copy-pasting:"), style="Titre.TLabel").pack(side="left")
        self.b_dessin = ttk.Button(auto, text=libelle_dessin(app.reglages.moteur_images), style="Grand.TButton",
                                   command=self._dessiner)
        self.b_dessin.pack(side="left", padx=8)
        choix_moteur(auto, app, self._moteur_change).pack(side="left", padx=(0, 8))
        self.v_manquantes = tk.BooleanVar(value=True)
        ttk.Checkbutton(auto, text=tr("Only the ticked scenes still without an image"),
                        variable=self.v_manquantes).pack(side="left")
        self.lbl_dessin = ttk.Label(cadre, foreground="#555", wraplength=900, justify="left",
                                    text=self._aide_moteur(app.reglages.moteur_images))
        self.lbl_dessin.grid(row=13, column=0, sticky="w")
        self._arret_dessin: threading.Event | None = None
        self.t_apercu = tk.Text(cadre, height=9, wrap="word", font=("Consolas", 9), state="disabled",
                                background="#f7f7f7")
        self.t_apercu.grid(row=7, column=0, sticky="nsew", pady=4)
        cadre.rowconfigure(7, weight=1)
        self.lbl2 = ttk.Label(cadre, text=tr("Paste each batch into a ChatGPT conversation that generates images, "
                                          "then download the zip file it offers."), foreground="#555")
        self.lbl2.grid(row=8, column=0, sticky="w")

        ttk.Label(cadre, text=tr("3. Load the returned zip files"), style="Titre.TLabel").grid(
            row=9, column=0, sticky="w", pady=(10, 0))
        etape3 = ttk.Frame(cadre)
        etape3.grid(row=10, column=0, sticky="ew", pady=4)
        ttk.Button(etape3, text=tr("Load the zip files (or images)…"), style="Grand.TButton",
                   command=self._charger).pack(side="left")
        ttk.Button(etape3, text=tr("Go back to the original visuals"), command=self._revenir).pack(side="left", padx=8)
        ttk.Button(etape3, text=tr("Close"), command=self._fermer).pack(side="right")
        self.lbl3 = ttk.Label(cadre, text="", foreground="#555", wraplength=900, justify="left")
        self.lbl3.grid(row=11, column=0, sticky="w")
        self._prompts: list[str] = []
        self.bind("<Escape>", lambda e: self._fermer())
        self.protocol("WM_DELETE_WINDOW", self._fermer)

    def _fermer(self):
        self.destroy()  # un dessin en cours continue : son compte rendu s'affichera à la fin

    @staticmethod
    def _aide_moteur(moteur: str) -> str:
        if moteur == "comfyui":
            return tr("ComfyUI draws the ticked scenes locally, on your graphics card (a few seconds per "
                    "image once the model is loaded), then attaches them to the project. It starts and stops "
                    "on its own. Its prompts are written by the AI chosen in AI and voice Settings › ComfyUI, with "
                    "its own style (the “Shared style” above is for ChatGPT).")
        return tr("Codex, connected to your ChatGPT subscription, draws the ticked scenes one by one "
                "then attaches them to the project (about one minute per image). No API key.")

    def _moteur_change(self, moteur: str):
        if self._arret_dessin is None:
            self.b_dessin.configure(text=libelle_dessin(moteur))
            self.lbl_dessin.configure(text=self._aide_moteur(moteur))

    def _dessiner(self):
        if self._arret_dessin is not None:  # second clic : arrêter
            self._arret_dessin.set()
            self.b_dessin.configure(state="disabled")
            self.lbl_dessin.configure(text=tr("Stop requested: finishing the current image…"))
            return
        choisies = [i for i, (c, _) in self.lignes.items() if c.get()]
        if not choisies:
            messagebox.showinfo(TITRE_APP, tr("Tick at least one scene."), parent=self)
            return

        def etat(texte):
            if self.winfo_exists():
                self.lbl_dessin.configure(text=texte)

        def fin(texte):
            self._arret_dessin = None
            if self.winfo_exists():
                self.b_dessin.configure(text=libelle_dessin(self.app.reglages.moteur_images), state="normal")
                self.lbl_dessin.configure(text=texte)
            else:
                messagebox.showinfo(TITRE_APP, texte)

        self._arret_dessin = self.app.dessiner_illustrations(
            self, etat, fin, choisies, {i: self.lignes[i][1].get() for i in choisies}, self._style(),
            self.v_sujet.get(), seulement_manquantes=bool(self.v_manquantes.get()))
        if self._arret_dessin is not None:
            self.b_dessin.configure(text=tr("Stop drawing"))

    def _cocher(self, oui: bool):
        for v_coche, _ in self.lignes.values():
            v_coche.set(oui)

    def _style(self) -> str:
        return self.t_style.get("1.0", "end").strip()

    def _preparer(self):
        choisies = [i for i, (c, _) in self.lignes.items() if c.get()]
        if not choisies:
            messagebox.showinfo(TITRE_APP, tr("Tick at least one scene."), parent=self)
            return
        self._prompts = self.app.preparer_illustrations(choisies, {i: self.lignes[i][1].get() for i in choisies},
                                                        self._style(), self.v_sujet.get())
        n = len(self._prompts)
        self.combo_lot.configure(values=[
            tr("Batch {k}: images {first} to {last}", k=k + 1, first=k * 10 + 1,
                              last=min((k + 1) * 10, len(choisies))) for k in range(n)])
        self.combo_lot.current(0)
        self.b_copier.configure(state="normal")
        self.b_enreg.configure(state="normal")
        self._afficher_lot()
        self.lbl2.configure(text=tr_n(
                        "{n} image in {batches}. Paste each batch into a ChatGPT conversation "
                        "that generates images, then download the zip file it offers.",
                        "{n} images in {batches}. Paste each batch into a ChatGPT conversation "
                        "that generates images, then download the zip file it offers.",
                        len(choisies), n=len(choisies), batches=tr_n("{m} batch", "{m} batches", n, m=n)))

    def _afficher_lot(self):
        k = max(0, self.combo_lot.current())
        self.t_apercu.configure(state="normal")
        self.t_apercu.delete("1.0", "end")
        self.t_apercu.insert("1.0", self._prompts[k] if self._prompts else "")
        self.t_apercu.configure(state="disabled")

    def _copier(self):
        if not self._prompts:
            return
        k = max(0, self.combo_lot.current())
        self.clipboard_clear()
        self.clipboard_append(self._prompts[k])
        self.lbl2.configure(text=tr("Batch {k} copied: paste it into ChatGPT.", k=k + 1))

    def _enregistrer(self):
        f = filedialog.asksaveasfilename(parent=self, title=tr("Save the illustrations prompt"),
                                         defaultextension=".txt", initialfile="prompt_illustrations.txt",
                                         filetypes=[(tr("Text"), "*.txt")])
        if f:
            separateur = "\n\n" + "=" * 60 + "\n\n"
            Path(f).write_text(separateur.join(f"LOT {k + 1}\n\n{p}" for k, p in enumerate(self._prompts)),
                               encoding="utf-8")
            self.lbl2.configure(text=tr("Prompt saved: {name}", name=Path(f).name))

    def _charger(self):
        texte = self.app.charger_illustrations(self)
        if texte is not None:
            self.lbl3.configure(text=texte)

    def _revenir(self):
        n = self.I.revenir(self.app.projet)
        if n:
            self.app._marquer_modifie()
            self.app._rafraichir_tout()
        self.lbl3.configure(text=tr_n("{n} scene returned to its original visual.",
                                     "{n} scenes returned to their original visuals.", n, n=n))


# Qui rédige les prompts d'images de ComfyUI : libellé anglais (clé de tr()) → valeur enregistrée dans les
# réglages (clé de comfyui.LIBELLES_REDACTEURS).
def redacteurs_prompts() -> dict[str, str]:
    """Qui rédige les prompts d'images de ComfyUI : libellé anglais (clé de tr()) → valeur enregistrée dans les
    réglages — comfyui.LIBELLES_REDACTEURS inversé, pour ne pas recopier la table."""
    from . import comfyui
    return {libelle: cle for cle, libelle in comfyui.LIBELLES_REDACTEURS.items()}


class FenetreReglages(tk.Toplevel):
    """Réglages d'Ollama, de Claude et ChatGPT, de ComfyUI et de Qwen3-TTS (enregistrés pour tous les projets)."""

    def __init__(self, app: Application, onglet: int = 0):
        from .i18n import LANGUES
        super().__init__(app)
        self.app = app
        self.title(tr("AI and voice settings"))
        self.transient(app)
        self.geometry("860x680")
        r = app.reglages
        self.v = {nom: (tk.BooleanVar(value=val) if isinstance(val, bool) else tk.StringVar(value=str(val)))
                  for nom, val in vars(r).items()}
        carnet = ttk.Notebook(self)
        carnet.pack(fill="both", expand=True, padx=10, pady=10)

        # --- Ollama ---------------------------------------------------------
        o = ttk.Frame(carnet, padding=12)
        carnet.add(o, text=tr("Ollama (scene writing)"))
        o.columnconfigure(1, weight=1)
        lignes = 0

        def ligne(parent, texte, widget, aide=""):
            nonlocal lignes
            ttk.Label(parent, text=texte).grid(row=lignes, column=0, sticky="w", pady=4, padx=(0, 8))
            widget.grid(row=lignes, column=1, sticky="ew")
            lignes += 1
            if aide:
                ttk.Label(parent, text=aide, foreground="#666", wraplength=470, justify="left").grid(
                    row=lignes, column=1, sticky="w")
                lignes += 1

        # --- Langue de l'interface ---------------------------------------------
        # Réglage vide = celle du système ; le choix s'applique au prochain démarrage (voir _enregistrer).
        self._langues = {tr("System default"): "", **{nom: code for code, nom in LANGUES.items()}}
        code = getattr(r, "langue", "")
        self.v_langue = tk.StringVar(value=LANGUES[code] if code in LANGUES else tr("System default"))
        ligne(o, tr("Language"), ttk.Combobox(o, textvariable=self.v_langue, state="readonly", width=20,
                                              values=list(self._langues)),
              tr("The new language will be used the next time the application starts."))

        ligne(o, tr("Address"), ttk.Entry(o, textvariable=self.v["ollama_url"]))
        cadre_m = ttk.Frame(o)
        self.combo_ollama = ttk.Combobox(cadre_m, textvariable=self.v["ollama_modele"])
        self.combo_ollama.pack(side="left", fill="x", expand=True)
        ttk.Button(cadre_m, text=tr("Test the connection"), command=self._tester_ollama).pack(side="left", padx=6)
        ligne(o, tr("Model"), cadre_m)
        ligne(o, tr("Context (tokens)"), ttk.Combobox(o, textvariable=self.v["ollama_contexte"], width=10,
                                                   values=["8192", "16384", "32768", "65536"]),
              tr("The prompt and the answer must fit in it: 32768 suits a text of a few pages."))
        ligne(o, tr("Temperature"), ttk.Spinbox(o, from_=0, to=1.5, increment=0.1, width=6,
                                            textvariable=self.v["ollama_temperature"]))
        ligne(o, "", ttk.Checkbutton(o, text=tr("Without a reflection phase (/no_think)"),
                                     variable=self.v["ollama_sans_reflexion"]),
              tr("Faster, and often better for writing in French with Qwen3 models."))
        ligne(o, "", ttk.Checkbutton(o, text=tr("Free the video memory after the answer"),
                                     variable=self.v["ollama_liberer_vram"]),
              tr("Unloads the model as soon as the answer is received, to leave the graphics card to Qwen3-TTS."))
        self.lbl_ollama = ttk.Label(o, text="", foreground="#555", wraplength=560)
        self.lbl_ollama.grid(row=lignes, column=0, columnspan=2, sticky="w", pady=8)

        # --- Claude et ChatGPT (abonnement) --------------------------------------
        a = ttk.Frame(carnet, padding=12)
        carnet.add(a, text=tr("Claude and ChatGPT (subscription)"))
        a.columnconfigure(1, weight=1)
        lignes = 0
        ttk.Label(a, foreground="#555", wraplength=640, justify="left",
                  text=tr("Without an API key: Whiteboard Studio uses Claude Code and Codex, the official command-line tools, connected to your Claude and ChatGPT subscriptions. install.bat installs and connects them. Leave the paths empty for an automatic search.")).grid(
            row=lignes, column=0, columnspan=2, sticky="w", pady=(0, 8))
        lignes += 1
        cadre_cl = ttk.Frame(a)
        ttk.Entry(cadre_cl, textvariable=self.v["claude_commande"]).pack(side="left", fill="x", expand=True)
        ttk.Button(cadre_cl, text=tr("Locate…"),
                   command=lambda: self._choisir_programme("claude_commande", "claude")).pack(side="left", padx=4)
        ttk.Button(cadre_cl, text=tr("Check"), command=self._verifier_claude).pack(side="left")
        ligne(a, tr("Claude Code"), cadre_cl, tr("Writes the script (“Generate with Claude” button of the AI assistant)."))
        ligne(a, tr("Claude model"), ttk.Combobox(a, textvariable=self.v["claude_modele"], width=12,
                                               values=["", "sonnet", "opus", "haiku"]),
              tr("Empty: the default model of Claude Code. “opus”: the most polished, uses up the quota faster."))
        self.lbl_claude = ttk.Label(a, text="", foreground="#555", wraplength=640, justify="left")
        ligne(a, "", self.lbl_claude)
        cadre_cx = ttk.Frame(a)
        ttk.Entry(cadre_cx, textvariable=self.v["codex_commande"]).pack(side="left", fill="x", expand=True)
        ttk.Button(cadre_cx, text=tr("Locate…"),
                   command=lambda: self._choisir_programme("codex_commande", "codex")).pack(side="left", padx=4)
        ttk.Button(cadre_cx, text=tr("Check"), command=self._verifier_codex).pack(side="left")
        ligne(a, tr("Codex (ChatGPT)"), cadre_cx, tr("Draws the illustrations with ChatGPT Images, one at a time."))
        from .forfait import OPTIONS_CODEX_DEFAUT
        ligne(a, tr("Codex options"), ttk.Entry(a, textvariable=self.v["codex_options"]),
              tr("Advanced. Empty = “{options}”. Change only if a new version of Codex refuses these options.",
                 options=OPTIONS_CODEX_DEFAUT))
        self.lbl_codex = ttk.Label(a, text="", foreground="#555", wraplength=640, justify="left")
        ligne(a, "", self.lbl_codex)

        # --- ComfyUI (illustrations en local) -------------------------------------
        from . import comfyui
        c = ttk.Frame(carnet, padding=12)
        carnet.add(c, text=tr("ComfyUI (local images)"))
        c.columnconfigure(1, weight=1)
        lignes = 0
        ttk.Label(c, foreground="#555", wraplength=660, justify="left",
                  text=tr("ComfyUI draws the illustrations on your graphics card, without a subscription: Whiteboard Studio starts and stops it on its own. install.bat installs it with its models (images, and video for later); an already installed ComfyUI, Film Studio’s for example, works too.")).grid(row=lignes, column=0, columnspan=2, sticky="w", pady=(0, 8))
        lignes += 1
        self.v_moteur = tk.BooleanVar(value=r.moteur_images == "comfyui")
        ligne(c, "", ttk.Checkbutton(c, text=tr("Use ComfyUI (local) to draw the illustrations"),
                                     variable=self.v_moteur),
              tr("Unchecked: ChatGPT, as before. The same check box sits next to the “Draw” buttons."))
        cadre_dc = ttk.Frame(c)
        ttk.Entry(cadre_dc, textvariable=self.v["comfyui_dossier"]).pack(side="left", fill="x", expand=True)
        ttk.Button(cadre_dc, text=tr("Locate…"), command=self._choisir_comfyui).pack(side="left", padx=4)
        ttk.Button(cadre_dc, text=tr("Detect"), command=self._detecter_comfyui).pack(side="left")
        ttk.Button(cadre_dc, text=tr("Check"), command=self._verifier_comfyui).pack(side="left", padx=(4, 0))
        ligne(c, tr("ComfyUI folder"), cadre_dc, tr("The ComfyUI_windows_portable folder (or the one that contains main.py)."))
        cadre_py_cf = ttk.Frame(c)
        ttk.Entry(cadre_py_cf, textvariable=self.v["comfyui_python"]).pack(side="left", fill="x", expand=True)
        ttk.Button(cadre_py_cf, text=tr("Locate…"), command=self._choisir_python_comfyui).pack(side="left", padx=4)
        ligne(c, tr("ComfyUI Python"), cadre_py_cf,
              tr("Empty: automatic search (python_embeded, venv, .bat launcher scripts…). Otherwise, the python.exe used by your ComfyUI launcher."))
        # Libellés des modèles (ceux du catalogue de comfyui) → clé enregistrée dans les réglages.
        libelles_cf = {**{k: m.libelle for k, m in comfyui.MODELES.items()}, "perso": "My workflow (API format)"}
        self._modeles_cf = {libelles_cf[k]: k for k in (*comfyui.MODELES_IMAGES, "perso")}
        self.v_modele_cf = tk.StringVar(value=tr(libelles_cf[r.comfyui_modele])
                                        if r.comfyui_modele in libelles_cf else "")
        ligne(c, tr("Image model"), ttk.Combobox(c, textvariable=self.v_modele_cf,
                                                 values=[tr(k) for k in self._modeles_cf],
                                                 state="readonly", width=28),
              tr("Z-Image Turbo: fast and sharp, recommended. “My workflow”: a workflow exported from ComfyUI via Workflow › Export (API), with “{PROMPT}” in the prompt field."))
        cadre_wf = ttk.Frame(c)
        ttk.Entry(cadre_wf, textvariable=self.v["comfyui_workflow"]).pack(side="left", fill="x", expand=True)
        ttk.Button(cadre_wf, text=tr("Locate…"), command=self._choisir_workflow).pack(side="left", padx=4)
        ligne(c, tr("My workflow"), cadre_wf)
        self.v_redacteur = tk.StringVar(value=_cle(redacteurs_prompts(), r.comfyui_redacteur))
        ligne(c, tr("Prompts written by"), ttk.Combobox(c, textvariable=self.v_redacteur, state="readonly",
                                                        values=[tr(k) for k in redacteurs_prompts()], width=42),
              tr("One single request for all the images: the AI describes in English the best image for each scene. “None”: the imposed idea, otherwise the title and the voice-over."))
        cadre_tl = ttk.Frame(c)
        ttk.Spinbox(cadre_tl, from_=512, to=2048, increment=64, width=6,
                    textvariable=self.v["comfyui_largeur"]).pack(side="left")
        ttk.Label(cadre_tl, text=tr(" × ")).pack(side="left")
        ttk.Spinbox(cadre_tl, from_=512, to=2048, increment=64, width=6,
                    textvariable=self.v["comfyui_hauteur"]).pack(side="left")
        ttk.Label(cadre_tl, text=tr("   steps (0 = recommended)")).pack(side="left")
        ttk.Spinbox(cadre_tl, from_=0, to=50, width=4, textvariable=self.v["comfyui_etapes"]).pack(side="left", padx=4)
        ligne(c, tr("Image size"), cadre_tl)
        self.t_style_cf = tk.Text(c, height=3, wrap="word", font=("Segoe UI", 9))
        self.t_style_cf.insert("1.0", r.comfyui_style or comfyui.STYLE_LOCAL_PAR_DEFAUT)
        ligne(c, tr("Style (English)"), self.t_style_cf, tr("Added to every prompt. Clear it to return to the default style."))
        ligne(c, tr("Launch options"), ttk.Entry(c, textvariable=self.v["comfyui_options"]),
              tr("Advanced, e.g. “--lowvram” if the video memory is short. Address: {url}", url=r.comfyui_url or ""))
        ligne(c, "", ttk.Checkbutton(c, text=tr("Stop ComfyUI after the images (frees the graphics card)"),
                                     variable=self.v["comfyui_arreter_apres"]))
        self.lbl_comfyui = ttk.Label(c, text="", foreground="#555", wraplength=660, justify="left")
        ligne(c, "", self.lbl_comfyui)

        # --- Qwen3-TTS ------------------------------------------------------
        t = ttk.Frame(carnet, padding=12)
        carnet.add(t, text=tr("Qwen3-TTS (voice-over)"))
        t.columnconfigure(1, weight=1)
        lignes = 0
        cadre_py = ttk.Frame(t)
        ttk.Entry(cadre_py, textvariable=self.v["tts_python"]).pack(side="left", fill="x", expand=True)
        ttk.Button(cadre_py, text=tr("Locate…"), command=self._choisir_python).pack(side="left", padx=4)
        ttk.Button(cadre_py, text=tr("Check"), command=self._verifier_tts).pack(side="left")
        ligne(t, tr("Qwen3-TTS Python"), cadre_py,
              tr("The python.exe of the environment where “qwen-tts” is installed, e.g. …\\qwen_env\\Scripts\\python.exe"))
        ligne(t, tr("Model"), ttk.Combobox(t, textvariable=self.v["tts_modele"], values=MODELES_TTS),
              tr("“Base”: clones the voice of the excerpt below. “CustomVoice”: preset voices."))
        cadre_ap = ttk.Frame(t)
        ttk.Combobox(cadre_ap, textvariable=self.v["tts_appareil"], width=8, values=["cuda:0", "cuda:1", "cpu"]).pack(side="left")
        ttk.Label(cadre_ap, text=tr("  Precision")).pack(side="left")
        ttk.Combobox(cadre_ap, textvariable=self.v["tts_precision"], width=9, state="readonly",
                     values=["bfloat16", "float16", "float32"]).pack(side="left", padx=4)
        ttk.Label(cadre_ap, text=tr("  Language")).pack(side="left")
        # Langue de la voix off : réglage vide = langue du projet. Libellé traduit à l'écran, nom anglais enregistré.
        self._langues_tts = {tr("Project language"): "", **{nom: nom for nom in LANGUES_TTS}}
        if r.tts_langue and r.tts_langue not in LANGUES_TTS:   # valeur libre saisie autrefois : montrée et conservée
            self._langues_tts[r.tts_langue] = r.tts_langue
        self.v.pop("tts_langue")
        self.v_tts_langue = tk.StringVar(value=r.tts_langue if r.tts_langue in self._langues_tts else tr("Project language"))
        ttk.Combobox(cadre_ap, textvariable=self.v_tts_langue, width=18,
                     values=list(self._langues_tts)).pack(side="left", padx=4)
        self.v_tts_langue.trace_add("write", lambda *_: self._maj_note_langue_tts())
        ligne(t, tr("Compute"), cadre_ap)
        cadre_ref = ttk.Frame(t)
        ttk.Entry(cadre_ref, textvariable=self.v["tts_voix_reference"]).pack(side="left", fill="x", expand=True)
        ttk.Button(cadre_ref, text=tr("Locate…"), command=self._choisir_reference).pack(side="left", padx=4)
        ligne(t, tr("Voice to clone"), cadre_ref, tr("A 10 to 20 second excerpt, clear speech, no music."))
        ligne(t, tr("What is said in it"), ttk.Entry(t, textvariable=self.v["tts_texte_reference"]),
              tr("Exact transcription of the excerpt: better likeness. Empty: only the timbre is copied."))
        ligne(t, tr("Speaker"), ttk.Entry(t, textvariable=self.v["tts_locuteur"]),
              tr("CustomVoice models only (empty = first available speaker)."))
        ligne(t, tr("Style instruction"), ttk.Entry(t, textvariable=self.v["tts_consigne"]),
              tr("CustomVoice models: e.g. “Calm and warm tone, moderate pace”."))
        cadre_vit = ttk.Frame(t)
        ttk.Spinbox(cadre_vit, from_=1, to=16, width=4, textvariable=self.v["tts_lot"]).pack(side="left")
        ttk.Label(cadre_vit, text=tr(" sentences at a time     keep the model loaded")).pack(side="left")
        ttk.Spinbox(cadre_vit, from_=0, to=60, width=4, textvariable=self.v["tts_garder_minutes"]).pack(side="left", padx=4)
        ttk.Label(cadre_vit, text=tr("min")).pack(side="left")
        ttk.Button(cadre_vit, text=tr("Free now"), command=self._liberer_tts).pack(side="left", padx=8)
        ligne(t, tr("Speed"), cadre_vit,
              tr("More sentences at a time = faster, as long as the video memory is enough (reduced on its own otherwise). Keeping the model loaded avoids reloading it at every generation."))
        cadre_essai = ttk.Frame(t)
        ttk.Button(cadre_essai, text=tr("Try the voice"), command=self._essai_voix).pack(side="left")
        self.lbl_tts = ttk.Label(cadre_essai, text="", foreground="#555", wraplength=360)
        self.lbl_tts.pack(side="left", padx=8)
        ligne(t, "", cadre_essai)
        self.lbl_note_tts = ttk.Label(t, text="", foreground="#b00020", wraplength=640, justify="left")
        ligne(t, "", self.lbl_note_tts)
        self._maj_note_langue_tts()

        bas = ttk.Frame(self, padding=(10, 0, 10, 10))
        bas.pack(fill="x")
        ttk.Button(bas, text=tr("Cancel"), command=self.destroy).pack(side="right")
        ttk.Button(bas, text=tr("Save"), command=self._enregistrer).pack(side="right", padx=6)
        carnet.select(onglet)
        self._file: queue.Queue = queue.Queue()
        self.after(150, self._lire)

    def _lire_valeurs(self) -> Reglages:
        r = Reglages()
        for nom, var in self.v.items():
            defaut = getattr(r, nom)
            try:
                brut = var.get()
                if isinstance(defaut, bool):
                    val = bool(brut)
                elif isinstance(defaut, int):
                    val = int(float(brut))
                elif isinstance(defaut, float):
                    val = float(str(brut).replace(",", "."))
                else:
                    val = str(brut).strip().strip('"')
            except (ValueError, tk.TclError):
                val = defaut
            setattr(r, nom, val)
        # Langue de la voix off : libellé traduit (« Langue du projet » = vide) ou nom de langue saisi tel quel
        texte = self.v_tts_langue.get()
        r.tts_langue = self._langues_tts.get(texte, texte.strip().strip('"'))
        from . import comfyui
        r.moteur_images = "comfyui" if self.v_moteur.get() else "chatgpt"
        r.comfyui_modele = _valeur(self._modeles_cf, self.v_modele_cf.get(), "z-image-turbo")
        r.comfyui_redacteur = _valeur(redacteurs_prompts(), self.v_redacteur.get(), "aucun")
        langue = self._langues.get(self.v_langue.get(), "")      # vide = celle du système
        if hasattr(r, "langue"):
            r.langue = langue
        # TODO(i18n): champ langue (Tâche 2) — sans le champ « langue » de Reglages, le choix n'est pas conservé
        style = self.t_style_cf.get("1.0", "end").strip()
        r.comfyui_style = "" if style == comfyui.STYLE_LOCAL_PAR_DEFAUT else style
        return r

    def _enregistrer(self):
        maitre = self.master
        avant = getattr(self.app.reglages, "langue", "")
        self.app.reglages = self._lire_valeurs()
        langue_changee = getattr(self.app.reglages, "langue", "") != avant
        self.app.reglages.enregistrer()
        self.destroy()
        if langue_changee:      # la boîte s'affiche une fois la fenêtre fermée
            messagebox.showinfo(tr("Language changed"),
                                tr("The new language will be used the next time the application starts."),
                                parent=maitre)

    def _choisir_python(self):
        f = filedialog.askopenfilename(parent=self, title=tr("python.exe of the Qwen3-TTS environment"),
                                       filetypes=[("Python", "python.exe python3 python"), (tr("All"), "*.*")])
        if f:
            self.v["tts_python"].set(f)

    def _choisir_reference(self):
        f = filedialog.askopenfilename(parent=self, title=tr("Voice excerpt to clone"), filetypes=[(tr(libelle), motif) for libelle, motif in TYPES_AUDIO])
        if f:
            self.v["tts_voix_reference"].set(f)

    def _en_tache(self, fonction, cle):
        def travail():
            try:
                self._file.put((cle, True, fonction()))
            except Exception as e:  # noqa: BLE001
                self._file.put((cle, False, str(e)))
        threading.Thread(target=travail, daemon=True).start()

    def _choisir_programme(self, cle: str, nom: str):
        types = [(nom, f"{nom}.exe {nom}.cmd {nom}"), (tr("All"), "*.*")]
        f = filedialog.askopenfilename(parent=self, title=tr("Program “{name}”", name=nom), filetypes=types)
        if f:
            self.v[cle].set(f)

    def _choisir_comfyui(self):
        d = filedialog.askdirectory(parent=self, title=tr("ComfyUI folder (ComfyUI_windows_portable…)"))
        if d:
            self.v["comfyui_dossier"].set(d)
            self._verifier_comfyui()

    def _choisir_python_comfyui(self):
        f = filedialog.askopenfilename(parent=self, title=tr("python.exe that launches ComfyUI"),
                                       filetypes=[("Python", "python.exe python3 python"), (tr("All"), "*.*")])
        if f:
            self.v["comfyui_python"].set(f)
            self._verifier_comfyui()

    def _choisir_workflow(self):
        f = filedialog.askopenfilename(parent=self, title=tr("ComfyUI workflow in API format"),
                                       filetypes=[(tr("API workflow"), "*.json"), (tr("All"), "*.*")])
        if f:
            self.v["comfyui_workflow"].set(f)
            self.v_modele_cf.set(tr("My workflow (API format)"))

    def _detecter_comfyui(self):
        from . import comfyui
        self.lbl_comfyui.configure(text=tr("Looking for ComfyUI…"), foreground="#555")
        r = self._lire_valeurs()  # lu ici : Tkinter ne se lit pas depuis un autre fil

        def chercher():
            trouves = comfyui.detecter(r)
            if not trouves:
                raise RuntimeError(tr("No ComfyUI found in the usual places: use “Locate…”, or run install.bat again to install it."))
            return trouves
        self._en_tache(chercher, "comfyui_detecte")

    def _verifier_comfyui(self):
        from . import comfyui
        r = self._lire_valeurs()
        self.lbl_comfyui.configure(text=tr("Checking ComfyUI…"), foreground="#555")
        self._en_tache(lambda: comfyui.verifier(r), "comfyui")

    def _verifier_claude(self):
        from .forfait import verifier_claude
        r = self._lire_valeurs()
        self.lbl_claude.configure(text=tr("Checking: sending a small test question to Claude…"))
        self._en_tache(lambda: verifier_claude(r), "claude")

    def _verifier_codex(self):
        from .forfait import verifier_codex
        r = self._lire_valeurs()
        self.lbl_codex.configure(text=tr("Checking Codex…"))
        self._en_tache(lambda: verifier_codex(r), "codex")

    def _tester_ollama(self):
        from .ollama import lister_modeles
        url = self.v["ollama_url"].get()
        self.lbl_ollama.configure(text=tr("Connecting…"))
        self._en_tache(lambda: lister_modeles(url), "ollama")

    def _verifier_tts(self):
        from .tts import diagnostiquer
        r = self._lire_valeurs()
        self.lbl_tts.configure(text=tr("Checking (PyTorch is starting, a few seconds)…"))
        self._en_tache(lambda: diagnostiquer(r), "tts")

    def _liberer_tts(self):
        from . import tts
        tts.liberer()
        self.lbl_tts.configure(text=tr("Qwen3-TTS stopped: video memory freed."))

    def _essai_voix(self):
        from . import tts
        from .i18n import langue_courante
        r = self._lire_valeurs()
        projet = getattr(self.app, "projet", None)   # lu ici : Tkinter ne se lit pas depuis un autre fil
        sortie = str(Path(tempfile.gettempdir()) / "whiteboard_essai_voix.wav")
        # Texte parlé, pas texte d'interface : dans la langue de la synthèse vocale (celle du projet si le réglage
        # est vide) si l'application la connaît.
        langue_essai = {"French": "fr", "English": "en", "Spanish": "es"}.get(tts.langue_tts(r, projet)) or langue_courante()
        phrase = tts.Phrase(tr("Hello! Here is a sample voice-over for Whiteboard Studio.", langue_essai), sortie)
        self.lbl_tts.configure(text=tr("Generating the sample (loading the model: please be patient)…"))

        def faire():
            tts.generer([phrase], r, projet=projet)
            return sortie
        self._en_tache(faire, "essai")

    def _maj_note_langue_tts(self):
        """Affiche, sous les réglages de Qwen3-TTS, une note quand la langue de la voix off n'est pas celle du
        projet ouvert (« Langue du projet » la suit toujours)."""
        from . import tts
        from .i18n import LANGUES
        if not self.winfo_exists():
            return
        texte = self.v_tts_langue.get()
        langue = self._langues_tts.get(texte, texte.strip().strip('"'))   # « Langue du projet » → vide
        projet = getattr(self.app, "projet", None)
        du_projet = tts.langue_tts(Reglages(tts_langue=""), projet)
        if tts.langue_tts(Reglages(tts_langue=langue), projet) == du_projet:
            self.lbl_note_tts.grid_remove()
            return
        self.lbl_note_tts.configure(text=tr(
            "Note: the voice-over language differs from the project language ({lang}).",
            lang=LANGUES.get(getattr(projet, "langue", None), langue)))
        self.lbl_note_tts.grid()

    def _lire(self):
        if not self.winfo_exists():
            return
        try:
            while True:
                cle, ok, res = self._file.get_nowait()
                if cle == "ollama":
                    if ok:
                        self.combo_ollama.configure(values=res)
                        if res and not self.v["ollama_modele"].get():
                            self.v["ollama_modele"].set(res[0])
                        self.lbl_ollama.configure(text=tr_n("Connected: {n} model installed.", "Connected: {n} models installed.", len(res), n=len(res)))
                    else:
                        self.lbl_ollama.configure(text=res)
                elif cle == "tts":
                    self.lbl_tts.configure(text=res)
                elif cle == "comfyui":
                    self.lbl_comfyui.configure(text=("✓ " if ok else "✗ ") + str(res),
                                               foreground="#2e7d32" if ok else "#b00020")
                elif cle == "comfyui_detecte":
                    if ok:
                        self.v["comfyui_dossier"].set(str(res[0].racine))
                        autres = "".join(tr("\n  also: {path}", path=i.racine) for i in res[1:])
                        self.lbl_comfyui.configure(text=tr("✓ Found: {path}{others}", path=res[0].racine, others=autres), foreground="#2e7d32")
                    else:
                        self.lbl_comfyui.configure(text=tr("✗ {message}", message=res), foreground="#b00020")
                elif cle in ("claude", "codex"):
                    etiquette = self.lbl_claude if cle == "claude" else self.lbl_codex
                    etiquette.configure(text=("✓ " if ok else "✗ ") + str(res),
                                        foreground="#2e7d32" if ok else "#b00020")
                elif cle == "essai":
                    if ok:
                        self.lbl_tts.configure(text=tr("Sample ready: playing."))
                        ouvrir_fichier(res)
                    else:
                        self.lbl_tts.configure(text=res)
        except queue.Empty:
            pass
        self.after(150, self._lire)


# --- Bibliothèque de visuels ---------------------------------------------------------------------
# Ce que l'utilisateur lit est traduit ; ce qui est écrit dans le projet reste le mot-clé français
# (« personne:femme,cheveux courts », « clipart:nom+etoile ») : c'est la syntaxe des projets existants.
# Les libellés anglais des choix de personnages sont donnés dans le même ordre que personnages.CHOIX_EMOTION,
# CHOIX_COIFFURE, CHOIX_PILOSITE, CHOIX_ACCESSOIRE, CHOIX_PEAU et CHOIX_VETEMENT (voir choix_personnage).
P_EMOTIONS_EN = ['happy', 'joyful', 'laughing', 'calm', 'thoughtful', 'explaining', 'focused', 'surprised', 'worried', 'sad', 'scared', 'angry', 'tired', 'suspicious', 'in love', 'overwhelmed', 'mischievous']
P_COIFFURES_EN = ['short hair', 'long hair', 'shoulder-length', 'bob cut', 'curly', 'afro', 'bun', 'bangs', 'braids', 'dreadlocks', 'bald', 'shaved head', 'gray hair', 'white hair', 'beanie', 'hat', 'hijab', 'turban', 'mohawk']
P_PILOSITE_EN = ['beard', 'short beard', 'goatee', 'mustache']
P_ACCESSOIRES_EN = ['glasses', 'round glasses', 'sunglasses', 'mask']
P_PEAUX_EN = ['light skin', 'tanned skin', 'olive skin', 'brown skin', 'dark skin']
P_VETEMENTS_EN = ['red', 'orange', 'yellow', 'green', 'turquoise', 'blue', 'pink', 'purple', 'gray', 'black']
# Choix « non précisé » et genre : libellé anglais → mot-clé français (« au hasard », « aucun » ne s'écrivent pas).
P_MOTS_EN = {"random": "au hasard", "none": "aucun", "no beard": "aucune", "woman": "femme", "man": "homme"}
# Visages atteignables seulement par un mot-clé tapé à la main : libellé anglais → pièce Open Peeps.
VISAGES_EN = {"neutral": "blank", "anxious": "concernedFear", "furious": "veryAngry", "annoyed": "angryWithFang",
              "greedy": "eatingHappy", "cute": "cute", "solemn": "solemn", "eyes closed": "eyesClosed",
              "contemptuous": "contempt", "old": "old"}
# Pastilles : libellé anglais → nom écrit dans le projet après « + » (vide = sans pastille).
PASTILLES_EN = {"No badge": "", "OK": "ok", "No": "non", "Warning": "attention", "Question": "question",
                "Plus": "plus", "Minus": "moins", "Star": "etoile", "Heart": "coeur", "Up": "hausse",
                "Down": "baisse"}
# Catégories de cliparts (les données les portent en français) : libellés anglais, dans l'ordre des données.
CATEGORIES_CLIPARTS_EN = ["Activities", "Animals and nature", "Food and drinks", "Objects", "People and body",
                          "Smileys and emotions", "Symbols", "Travel and places"]


def _choix(libelles: list[str], mots: list[str]) -> list[tuple[str, str]]:
    """(libellé anglais, mot-clé français) de chaque choix, rang à rang ; les deux listes doivent correspondre."""
    if len(libelles) != len(mots):
        raise ValueError(tr("Internal error: {n} labels for {m} persona keywords", n=len(libelles), m=len(mots)))
    return list(zip(libelles, mots))


def choix_personnage(P) -> list[tuple[str, list[tuple[str, str]]]]:
    """Champs d'un personnage : (libellé anglais, choix en (libellé anglais, mot-clé français))."""
    hasard, aucun, sans_barbe = P_MOTS_EN["random"], P_MOTS_EN["none"], P_MOTS_EN["no beard"]
    return [
        ("Gender", [(k, P_MOTS_EN[k]) for k in ("random", "woman", "man")]),
        ("Expression", _choix(P_EMOTIONS_EN, P.CHOIX_EMOTION)),
        ("Hair", [("random", hasard)] + _choix(P_COIFFURES_EN, P.CHOIX_COIFFURE)),
        ("Beard", [("no beard", sans_barbe)] + _choix(P_PILOSITE_EN, P.CHOIX_PILOSITE)),
        ("Accessory", [("none", aucun)] + _choix(P_ACCESSOIRES_EN, P.CHOIX_ACCESSOIRE)),
        ("Skin", [("random", hasard)] + _choix(P_PEAUX_EN, P.CHOIX_PEAU)),
        ("Clothing", [("random", hasard)] + _choix(P_VETEMENTS_EN, P.CHOIX_VETEMENT)),
    ]


def resume_personnage(P, description: str) -> str:
    """Ce qui a été compris d'une description de personnage, dans la langue de l'interface — pendant traduit de
    personnages.description_lisible (qui résume en français) : mêmes mots-clés retenus, même ordre."""
    c = P.analyser(description)
    expression = next((k for k, m in zip(P_EMOTIONS_EN, P.CHOIX_EMOTION)
                       if P.EMOTIONS.get(P._norm(m)) == c["face"]), None) \
        or next((k for k, visage in VISAGES_EN.items() if visage == c["face"]), c["face"])
    coiffure = next((k for k, m in zip(P_COIFFURES_EN, P.CHOIX_COIFFURE)
                     if P.COIFFURES.get(P._norm(m)) == c["head"]), None)
    elements = [tr('expression “{expression}”', expression=tr(expression)),
                tr('hair “{hair}”', hair=tr(coiffure)) if coiffure else tr("hair drawn at random")]
    elements += [tr(mot) for mot, present in (("beard", c["facialHair"]), ("glasses", c["accessories"]),
                                               ("mask", c["mask"])) if present]
    return ", ".join(elements)


def libelle_categorie(categorie: str) -> str:
    """Libellé anglais d'une catégorie de visuels : traduit si les cliparts la portent en français, telle quelle
    sinon (les icônes la portent déjà en anglais, ou catégorie ajoutée depuis)."""
    return next((k for k in CATEGORIES_CLIPARTS_EN if tr(k, "fr") == categorie), categorie)


class SelecteurIcones(tk.Toplevel):
    """Bibliothèque de visuels : cliparts en couleur, icônes au trait, personnages modulaires.

    `rappel` reçoit la source choisie : « clipart:nom », « icone:nom » ou « personne:… »,
    éventuellement suivie d'une pastille (« +ok », « +non »…).
    """

    TAILLE = 56
    PAR_LIGNE = 9
    MAX = 270
    # Libellés anglais (clés de tr()) : traduits à l'affichage, jamais au chargement du module.
    GENRES = {"clipart": ("Color cliparts", PREFIXE_CLIPART, chercher_cliparts, categories_cliparts,
                          vignette_clipart),
              "icone": ("Line icons", PREFIXE_ICONE, chercher_icones, categories_icones, vignette_icone),
              "personne": ("Characters", "personne:", None, None, None)}
    _dernier_genre = "clipart"

    def __init__(self, parent, rappel, genre: str | None = None):
        from . import personnages as P
        from .vecteur import PASTILLES
        super().__init__(parent)
        self.P = P
        self.title(tr("Visual library"))
        self.transient(parent)
        self.geometry("740x620")
        self.rappel = rappel
        self._images: dict[str, ImageTk.PhotoImage] = {}
        self._noms: list[str] = []
        self._choix: str | None = None
        self._job = None
        self._gen = 0

        onglets = ttk.Frame(self, padding=(8, 8, 8, 0))
        onglets.pack(fill="x")
        self.v_genre = tk.StringVar(value=genre or SelecteurIcones._dernier_genre)
        for code, (libelle, *_r) in self.GENRES.items():
            ttk.Radiobutton(onglets, text=tr(libelle), value=code, variable=self.v_genre,
                            command=self._changer_genre).pack(side="left", padx=(0, 14))
        self.lbl_nb = ttk.Label(onglets, text="", foreground="#666")
        self.lbl_nb.pack(side="right")

        # --- recherche (cliparts, icônes) -------------------------------------
        self.cadre_recherche = ttk.Frame(self)
        haut = ttk.Frame(self.cadre_recherche, padding=8)
        haut.pack(fill="x")
        ttk.Label(haut, text=tr("Search")).pack(side="left")
        self.v_req = tk.StringVar()
        self.champ = ttk.Entry(haut, textvariable=self.v_req, width=24)
        self.champ.pack(side="left", padx=6)
        self.v_cat = tk.StringVar(value=tr("All categories"))
        self.combo_cat = ttk.Combobox(haut, textvariable=self.v_cat, state="readonly", width=24)
        self.combo_cat.pack(side="left", padx=6)
        self._categories: dict[str, str] = {}     # libellé affiché → catégorie demandée à la recherche
        self.v_req.trace_add("write", lambda *a: self._planifier())
        self.v_cat.trace_add("write", lambda *a: self._planifier())
        cadre = ttk.Frame(self.cadre_recherche)
        cadre.pack(fill="both", expand=True, padx=8)
        self.canvas = tk.Canvas(cadre, background="white", highlightthickness=0)
        defil = ttk.Scrollbar(cadre, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=defil.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        defil.pack(side="right", fill="y")
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120), "units"))
        self.canvas.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-2, "units"))
        self.canvas.bind("<Button-5>", lambda e: self.canvas.yview_scroll(2, "units"))

        # --- composition d'un personnage --------------------------------------
        self.cadre_perso = ttk.Frame(self, padding=10)
        form = ttk.Frame(self.cadre_perso)
        form.pack(side="left", fill="y")
        self.v_p = {}
        self._perso = {nom: dict(choix) for nom, choix in choix_personnage(P)}   # champ → {libellé : mot-clé}
        for i, (nom, choix) in enumerate(choix_personnage(P)):
            ttk.Label(form, text=tr(nom)).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 8))
            v = tk.StringVar(value=tr(choix[0][0]))
            ttk.Combobox(form, textvariable=v, values=[tr(k) for k, _ in choix], state="readonly",
                         width=20).grid(row=i, column=1)
            v.trace_add("write", lambda *a: self._apercu_perso())
            self.v_p[nom] = v
        ttk.Button(form, text=tr("Another draw"), command=self._autre_tirage).grid(row=len(self.v_p), column=1,
                                                                              sticky="w", pady=8)
        self._tirage = 0
        self.lbl_perso = ttk.Label(form, text="", foreground="#555", wraplength=260, justify="left")
        self.lbl_perso.grid(row=len(self.v_p) + 1, column=0, columnspan=2, sticky="w")
        self.canvas_perso = tk.Canvas(self.cadre_perso, width=320, height=320, background="white",
                                      highlightthickness=0)
        self.canvas_perso.pack(side="right", padx=10)

        # --- bas : pastille et validation -------------------------------------
        bas = ttk.Frame(self, padding=8)
        bas.pack(fill="x", side="bottom")
        self.lbl = ttk.Label(bas, text=tr("Click a visual, then “Choose” (or double-click)."))
        self.lbl.pack(side="left")
        ttk.Button(bas, text=tr("Cancel"), command=self.destroy).pack(side="right")
        self.b_ok = ttk.Button(bas, text=tr("Choose"), command=self._valider, state="disabled")
        self.b_ok.pack(side="right", padx=6)
        # Libellés des pastilles → nom écrit dans le projet ; seules les pastilles connues de vecteur sont proposées.
        self._pastilles = {k: v for k, v in PASTILLES_EN.items() if not v or v in PASTILLES}
        self.v_pastille = tk.StringVar(value=tr(next(iter(self._pastilles))))
        ttk.Combobox(bas, textvariable=self.v_pastille, values=[tr(k) for k in self._pastilles],
                     state="readonly", width=13).pack(side="right", padx=6)
        ttk.Label(bas, text=tr("Badge")).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self._valider())
        self._changer_genre()

    @property
    def _g(self):
        return self.GENRES[self.v_genre.get()]

    def _changer_genre(self):
        SelecteurIcones._dernier_genre = self.v_genre.get()
        self._choix = None
        if self.v_genre.get() == "personne":
            self.cadre_recherche.pack_forget()
            self.cadre_perso.pack(fill="both", expand=True)
            self.lbl_nb.configure(text=tr("584,000 combinations"))
            self._apercu_perso()
            return
        self.cadre_perso.pack_forget()
        self.cadre_recherche.pack(fill="both", expand=True)
        self.champ.focus_set()
        categories = self._g[3]()
        self.combo_cat.configure(values=[tr("All categories")] + [tr(libelle_categorie(cat)) for cat in categories])
        self._categories = {tr(libelle_categorie(cat)): cat for cat in categories}
        self.v_cat.set(tr("All categories"))
        self.b_ok.configure(state="disabled")
        self._planifier(10)

    # --- personnages -----------------------------------------------------------
    def _description_perso(self) -> str:
        mots = []
        for nom, table in self._perso.items():
            val = _valeur(table, self.v_p[nom].get())      # le mot-clé français, jamais le libellé affiché
            if val and not val.startswith(("au hasard", "aucun")):
                mots.append(val)
        if self._tirage:
            mots.append(f"tirage {self._tirage}")
        return "personne:" + ",".join(mots)

    def _autre_tirage(self):
        self._tirage += 1
        self._apercu_perso()

    def _apercu_perso(self):
        from .vecteur import charger_vecteur, rendre_vecteur
        desc = self._description_perso()
        try:
            r = rendre_vecteur(charger_vecteur(desc), 300, 300, 2, 4, (255, 255, 255), (30, 30, 30))
        except Exception as e:  # noqa: BLE001
            self.lbl_perso.configure(text=tr("Error: {message}", message=e))
            return
        from PIL import Image
        img = Image.fromarray(r.finale) if r.finale is not None else Image.new("RGB", (300, 300), "white")
        self._img_perso = ImageTk.PhotoImage(img)
        self.canvas_perso.delete("all")
        self.canvas_perso.create_image(160, 160, image=self._img_perso)
        self._choix = desc
        self.b_ok.configure(state="normal")
        self.lbl.configure(text=desc)
        self.lbl_perso.configure(text=tr("Understood: {summary}", summary=resume_personnage(self.P, desc)))

    # --- cliparts et icônes ---------------------------------------------------
    def _planifier(self, delai: int = 250):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(delai, self._rechercher)

    def _rechercher(self):
        self._job = None
        if self.v_genre.get() == "personne":
            return
        cat = self.v_cat.get()
        cat = self._categories.get(self.v_cat.get(), "")
        self._noms = self._g[2](self.v_req.get(), cat, limite=self.MAX)
        self.lbl_nb.configure(text=tr_n("{n}{plus} result", "{n}{plus} results", len(self._noms), n=len(self._noms),
                                        plus="+" if len(self._noms) == self.MAX else ""))
        self._gen += 1
        self.canvas.delete("all")
        self.canvas.yview_moveto(0)
        pas = self.TAILLE + 22
        lignes = (len(self._noms) + self.PAR_LIGNE - 1) // self.PAR_LIGNE
        self.canvas.configure(scrollregion=(0, 0, pas * self.PAR_LIGNE, lignes * (pas + 8) + 10))
        if not self._noms:
            self.canvas.create_text(20, 20, anchor="nw", text=tr("No results."), fill="#666")
        self._afficher(0, self._gen)

    def _afficher(self, debut, gen):
        if gen != self._gen or not self.winfo_exists() or self.v_genre.get() == "personne":
            return
        pas = self.TAILLE + 22
        genre, vignette = self.v_genre.get(), self._g[4]
        for i in range(debut, min(debut + 30, len(self._noms))):
            nom = self._noms[i]
            cle = f"{genre}:{nom}"
            if cle not in self._images:
                self._images[cle] = ImageTk.PhotoImage(vignette(nom, self.TAILLE))
            x = (i % self.PAR_LIGNE) * pas + pas / 2 + 4
            y = (i // self.PAR_LIGNE) * (pas + 8) + self.TAILLE / 2 + 10
            tag = f"i{i}"
            self.canvas.create_rectangle(x - pas / 2 + 2, y - self.TAILLE / 2 - 6, x + pas / 2 - 2,
                                         y + self.TAILLE / 2 + 22, outline="", fill="white", tags=(tag, "fond"))
            self.canvas.create_image(x, y, image=self._images[cle], tags=(tag,))
            court = nom if len(nom) <= 12 else nom[:11] + "…"
            self.canvas.create_text(x, y + self.TAILLE / 2 + 10, text=court, font=("Segoe UI", 8),
                                    fill="#555", tags=(tag,))
            self.canvas.tag_bind(tag, "<Button-1>", lambda e, n=nom, t=tag: self._selectionner(n, t))
            self.canvas.tag_bind(tag, "<Double-Button-1>", lambda e, n=nom: (self._selectionner(n, None), self._valider()))
        if debut + 30 < len(self._noms):
            self.after(1, self._afficher, debut + 30, gen)

    def _selectionner(self, nom, tag):
        self._choix = self._g[1] + nom
        self.canvas.itemconfigure("fond", fill="white")
        if tag:
            for item in self.canvas.find_withtag(tag):
                if "fond" in self.canvas.gettags(item):
                    self.canvas.itemconfigure(item, fill="#dbe8fb")
        self.lbl.configure(text=tr("Selected: {name}", name=nom))
        self.b_ok.configure(state="normal")

    def _valider(self):
        if self._choix:
            source = self._choix
            pastille = _valeur(self._pastilles, self.v_pastille.get(), "")
            if pastille:
                source += "+" + pastille
            self.destroy()
            self.rappel(source)


def lancer(chemin_projet: str | None = None, langue: str | None = None) -> None:
    if chemin_projet is None and len(sys.argv) > 1 and sys.argv[1].lower().endswith(".json"):
        chemin_projet = sys.argv[1]
    if sys.platform == "win32":
        try:  # textes nets sur les écrans haute résolution
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    Application(chemin_projet, langue=langue).mainloop()
