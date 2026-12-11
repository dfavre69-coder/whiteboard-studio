"""Interface traduite : fenêtre principale (whiteboard/gui.py, première partie).

La fenêtre se construit en anglais et en espagnol à partir de réglages vierges — jamais du fichier de réglages
de l'utilisateur ; les listes déroulantes des dictionnaires de libellés affichent des textes traduits et la
sélection relit la valeur interne, jamais le libellé ; le français reste celui d'origine, à l'octet près.

Tk absent → tout le fichier est sauté ; Tk présent mais sans affichage → seuls les tests qui ouvrent une fenêtre.
"""
from __future__ import annotations

import importlib

import pytest

from whiteboard import i18n
from i18n_lint import CARACTERES_FRANCAIS_SEULS, CARACTERES_NON_ANGLAIS

try:
    import tkinter
    import tkinter.ttk as ttk
    tkinter.Tcl()
except Exception:  # noqa: BLE001 — ImportError (tkinter absent) ou TclError
    TK_CHARGE = False
else:
    TK_CHARGE = True

pytestmark = pytest.mark.skipif(not TK_CHARGE, reason="Tk indisponible : l'interface ne peut pas être testée")


@pytest.fixture
def gui():
    """whiteboard.gui, importé ici seulement : le module importe Tk, il n'est chargeable que si Tk l'est."""
    return importlib.import_module("whiteboard.gui")


@pytest.fixture
def ouvrir(gui, monkeypatch):
    """Ouvre des fenêtres Application() avec des réglages vierges dont la langue vaut `code` (None : pas de
    réglage, la langue vient du système) ; ferme chaque fenêtre en fin de test."""
    fenetres: list = []

    def ouvrir_fenetre(code: str | None = None):
        reglages = gui.Reglages()
        if code is not None:
            reglages.langue = code
        monkeypatch.setattr(gui.Reglages, "charger", staticmethod(lambda: reglages))
        try:
            app = gui.Application()
        except tkinter.TclError as e:      # Tk se charge, mais aucun affichage n'est disponible
            pytest.skip(f"Tk sans affichage : {e}")
        app.withdraw()
        fenetres.append(app)
        return app

    yield ouvrir_fenetre
    for app in fenetres:
        app.destroy()


def _widgets(fenetre):
    """Tous les widgets de l'arbre, dans l'ordre de création (profondeur d'abord)."""
    for enfant in fenetre.winfo_children():
        yield enfant
        yield from _widgets(enfant)


def _textes(fenetre, classe) -> list[str]:
    """Textes des widgets de cette classe dans la fenêtre, textes vides exclus."""
    return [w.cget("text") for w in _widgets(fenetre) if isinstance(w, classe) and w.cget("text")]


def _combobox(fenetre, variable) -> ttk.Combobox:
    """La liste déroulante liée à cette variable tkinter."""
    return next(w for w in _widgets(fenetre) if isinstance(w, ttk.Combobox)
                and w.cget("textvariable") == str(variable))


def _chaines(donnees) -> set[str]:
    """Toutes les chaînes d'une structure imbriquée (dictionnaires, listes, tuples)."""
    if isinstance(donnees, dict):
        elements = list(donnees.values())
    elif isinstance(donnees, (list, tuple)):
        elements = list(donnees)
    else:
        return {donnees} if isinstance(donnees, str) else set()
    return set().union(*(_chaines(element) for element in elements)) if elements else set()


@pytest.mark.parametrize("code, titre", [("en", "Untitled — Whiteboard Studio"),
                                         ("es", "Sin título — Whiteboard Studio")])
def test_fenetre_principale_en_et_es(ouvrir, code, titre):
    i18n.definir_langue("fr")                    # la langue vient des réglages, pas d'un appel antérieur
    app = ouvrir(code)
    app.update_idletasks()
    assert i18n.langue_courante() == code
    assert app.title() == titre
    boutons = _textes(app, ttk.Button)
    assert boutons and boutons[0] == i18n.tr("New")
    interdits = CARACTERES_NON_ANGLAIS if code == "en" else CARACTERES_FRANCAIS_SEULS
    reste = [texte for texte in boutons if any(caractere in interdits for caractere in texte.lower())]
    assert not reste, f"textes non traduits ({code}) : {reste}"
    affiches = (("New", boutons[0]), ("Ready.", app.label_etat.cget("text")),
                ("Export the video…", app.bouton_export.cget("text")))
    for cle, texte in affiches:
        assert texte == i18n.tr(cle)
        if code == "en":                        # l'anglais est la source : le texte est la clé
            assert texte == cle
        else:                                   # l'espagnol est une vraie traduction : ni l'anglais ni le français
            assert texte != cle and texte in i18n.catalogue("es").values()


def test_langue_du_systeme_sans_reglage(ouvrir, monkeypatch):
    """Réglages sans langue (utilisateur qui n'a rien réglé) : la langue est celle du système."""
    for nom in ("LC_ALL", "LC_MESSAGES"):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.setenv("LANG", "es_ES.UTF-8")
    app = ouvrir(None)
    assert i18n.langue_courante() == "es"
    assert _textes(app, ttk.Button)[0] == i18n.catalogue("es")["New"]


def test_listes_deroulantes_affichent_des_libelles_et_relisent_la_valeur(ouvrir, gui):
    app = ouvrir("es")
    dictionnaires = (("v_mode", gui.MODES), ("v_format", gui.FORMATS), ("v_transition", gui.TRANSITIONS),
                     ("v_rythme", gui.RYTHMES), ("v_sous_titres", gui.SOUS_TITRES))
    for nom, dico in dictionnaires:
        assert list(_combobox(app, getattr(app, nom))["values"]) == [i18n.tr(k) for k in dico], nom
    assert list(_combobox(app, app.v_main)["values"]) == [i18n.tr(k) for k in gui.MAINS] + [i18n.tr("Custom image…")]
    assert app.v_mode.get() == i18n.tr("Drawing then colors")        # valeur interne « couleur » par défaut
    libelles = {i18n.tr(k) for _, dico in dictionnaires for k in dico}
    assert not [texte for texte in libelles
                if any(caractere in CARACTERES_FRANCAIS_SEULS for caractere in texte.lower())], "libellés français"

    # ce que l'utilisateur choisit (un libellé traduit) devient la valeur interne — jamais le libellé
    app.v_mode.set(i18n.tr("Line drawing only"))
    app._formulaire_modifie()
    assert app.scene.mode == "trait"
    app.v_transition.set(i18n.tr("Crossfade"))
    app.v_rythme.set(i18n.tr("Short (fast-paced, no dead time)"))
    app.v_sous_titres.set(i18n.tr("Karaoke (colored word)"))
    app.v_format.set(i18n.tr("1280 × 720 (HD)"))
    app.v_main.set(i18n.tr("Left hand"))
    app._reglages_modifies()
    app._choix_main()
    p = app.projet
    assert (p.transition, p.rythme, p.sous_titres, p.main) == ("fondu", "short", "karaoke", "gauche")
    assert (p.largeur, p.hauteur) == (1280, 720)
    assert app.v_main.get() == i18n.tr("Left hand")
    assert not libelles & _chaines(p.vers_dict()), "un libellé traduit s'est retrouvé dans le projet"

    # format hors presets : la taille s'affiche telle quelle et n'est pas écrasée
    app.projet.largeur, app.projet.hauteur = 1000, 500
    app._rafraichir_tout()
    assert app.v_format.get() == i18n.tr("{width} × {height}", width=1000, height=500)
    app._reglages_modifies()
    assert (app.projet.largeur, app.projet.hauteur) == (1000, 500)


def test_cle_et_valeur(gui):
    """_cle : valeur interne → libellé affiché (le premier si elle est inconnue) ; _valeur : libellé affiché →
    valeur interne (defaut si le texte n'est pas un libellé)."""
    i18n.definir_langue("en")
    assert gui._cle(gui.MODES, "trait") == "Line drawing only"
    assert gui._cle(gui.FORMATS, (1000, 500)) == "1920 × 1080 (YouTube, Full HD)"
    assert gui._valeur(gui.MODES, "Line drawing only") == "trait"
    assert gui._valeur(gui.FORMATS, "800 × 600") is None
    assert gui._valeur(gui.SOUS_TITRES, "None") == ""
    i18n.definir_langue("fr")
    assert gui._cle(gui.MODES, "couleur") == "Dessin puis couleurs"
    assert gui._valeur(gui.MODES, "Dessin au trait seulement") == "trait"


def test_francais_inchange(ouvrir, gui):
    """Zéro changement visible pour un utilisateur français : les textes sont ceux d'origine, à l'octet près."""
    app = ouvrir("fr")
    assert i18n.tr("Drawing then colors") == "Dessin puis couleurs"
    assert [i18n.tr(k) for k in gui.MODES] == ["Dessin puis couleurs", "Dessin au trait seulement"]
    assert [i18n.tr(k) for k in gui.TRANSITIONS] == ["Glisser vers la gauche", "Fondu", "Coupe franche"]
    assert [i18n.tr(k) for k in gui.RYTHMES] == ["Normal (vidéo longue)", "Short (nerveux, sans temps mort)"]
    assert [i18n.tr(k) for k in gui.SOUS_TITRES] == ["Aucun", "Simple (groupes de mots)", "Karaoké (mot en couleur)"]
    assert [i18n.tr(k) for k in gui.FORMATS] == [
        "1920 × 1080 (YouTube, Full HD)", "1280 × 720 (HD)", "3840 × 2160 (4K)",
        "1080 × 1920 (Shorts, vertical)", "1080 × 1080 (carré)"]
    assert [i18n.tr(k) for k in gui.MAINS] == ["Main droite", "Main gauche"]
    assert [(i18n.tr(libelle), motif) for libelle, motif in gui.TYPES_IMAGE] == [
        ("Images et dessins vectoriels", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.svg"),
        ("Dessins vectoriels (SVG)", "*.svg"), ("Tous les fichiers", "*.*")]
    assert [(i18n.tr(libelle), motif) for libelle, motif in gui.TYPES_AUDIO] == [
        ("Audio", "*.wav *.mp3 *.m4a *.ogg *.flac *.aac"), ("Tous les fichiers", "*.*")]
    assert [(i18n.tr(libelle), motif) for libelle, motif in gui.TYPES_PROJET] == [("Projet Whiteboard", "*.json")]
    assert (gui.libelle_dessin("comfyui"), gui.libelle_dessin("chatgpt")) == (
        "Dessiner avec ComfyUI (local)", "Dessiner avec ChatGPT (abonnement)")
    assert gui.choix_moteur(app, app).cget("text") == "Utiliser ComfyUI (local)"
    assert app.title() == "Sans titre — Whiteboard Studio"
    assert _textes(app, ttk.Button)[:11] == [
        "Nouveau", "Ouvrir…", "Enregistrer", "Enregistrer sous…", "Plan texte…", "Assistant IA…",
        "Réglages IA et voix…", "Démo", "Exporter la vidéo…", "Aperçu animé", "+ Ajouter ▾"]
    assert app.label_etat.cget("text") == "Prêt."
    assert app.scene.titre == "Ma première scène"
    assert tuple(app.liste.get(0, "end")) == (" 1. Ma première scène",)
    assert app.label_duree.cget("text") == "1 scène · ≈ 0 min 08 s\n(hors calage sur les voix off)"
    app._marquer_modifie()
    assert app.title() == "● Sans titre — Whiteboard Studio"


def test_projet_langue_liste(ouvrir):
    """La liste « Langue du projet » affiche les noms des langues, chacun dans sa langue ; un projet neuf prend la
    langue de l'interface, et le choix change projet.langue et marque le projet modifié."""
    app = ouvrir("en")
    noms = list(i18n.LANGUES.values())
    liste = next(w for w in _widgets(app) if isinstance(w, ttk.Combobox) and list(w["values"]) == noms)
    assert liste.get() == "English" and app.projet.langue == "en"
    assert str(liste.cget("state")) == "readonly"
    liste.set("Français")                        # ce que fait Tk quand l'utilisateur choisit une entrée
    assert app.projet.langue == "fr" and app.modifie
    app.projet.langue = "es"
    app._rafraichir_tout()
    assert liste.get() == "Español"
