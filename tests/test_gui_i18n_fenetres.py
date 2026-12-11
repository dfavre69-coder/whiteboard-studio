"""i18n : fenêtres Réglages et Bibliothèque de visuels — tables d'affichage, listes déroulantes, choix de la langue.

Deux parties :
  · les tables de la bibliothèque (libellés anglais ↔ mots-clés français écrits dans le projet) et les catalogues,
    vérifiées sans interface ;
  · la construction des deux fenêtres en anglais et en espagnol, saute sans affichage, et tant que gui.py n'importe
    pas encore tr() (import apporté par la fusion de la tâche 3 : le test se réactive de lui-même ensuite).
"""
import tkinter as tk
from tkinter import ttk

import pytest

from whiteboard import i18n
from whiteboard import personnages as P
from whiteboard.vecteur import PASTILLES, categories_cliparts

# Textes d'interface de gui.py hors tr() : import de tr()/tr_n() apporté par la fusion de la tâche 3.
try:
    from whiteboard import gui
    GUI_TR = hasattr(gui, "tr")
except Exception:  # noqa: BLE001  (module sans tkinter disponible)
    gui = None
    GUI_TR = False
try:
    tk.Tcl()
    AFFICHAGE = True
except tk.TclError:
    AFFICHAGE = False


def _sans(lst, caracteres):
    return [v for v in lst if any(c in v for c in caracteres)]


def test_tables_bibliotheque_coherentes():
    """Un libellé anglais par mot-clé de personnages.CHOIX_*, dans le même ordre : le mot-clé français de chaque
    choix est la traduction française de son libellé."""
    for libelles, mots in ((gui.P_EMOTIONS_EN, P.CHOIX_EMOTION), (gui.P_COIFFURES_EN, P.CHOIX_COIFFURE),
                           (gui.P_PILOSITE_EN, P.CHOIX_PILOSITE), (gui.P_ACCESSOIRES_EN, P.CHOIX_ACCESSOIRE),
                           (gui.P_PEAUX_EN, P.CHOIX_PEAU), (gui.P_VETEMENTS_EN, P.CHOIX_VETEMENT)):
        assert len(libelles) == len(mots)
        assert [i18n.tr(k, "fr") for k in libelles] == mots
    # Champs : les libellés des choix couvrent les tables de personnages, les mots-clés français aussi.
    champs = gui.choix_personnage(P)
    assert [nom for nom, _ in champs] == ["Gender", "Expression", "Hair", "Beard", "Accessory", "Skin", "Clothing"]
    francais = {mot for _, choix in champs for _, mot in choix}
    assert francais == {"au hasard", "femme", "homme", "aucun", "aucune"} | set(P.CHOIX_EMOTION) | set(P.CHOIX_COIFFURE) \
        | set(P.CHOIX_PILOSITE) | set(P.CHOIX_ACCESSOIRE) | set(P.CHOIX_PEAU) | set(P.CHOIX_VETEMENT)
    # Pastilles : les noms écrits sont ceux de vecteur.PASTILLES, les libellés français ceux d'origine.
    assert {v for v in gui.PASTILLES_EN.values() if v} <= set(PASTILLES)
    assert [i18n.tr(k, "fr") for k in gui.PASTILLES_EN] == ["sans pastille", "ok", "non", "attention", "question",
                                                            "plus", "moins", "etoile", "coeur", "hausse", "baisse"]
    # Catégories de cliparts : un libellé anglais pour chacune, dont la traduction française est la catégorie.
    assert {i18n.tr(k, "fr") for k in gui.CATEGORIES_CLIPARTS_EN} == set(categories_cliparts())
    for cle in list(gui.VISAGES_EN) + list(gui.PASTILLES_EN) + [k for _, c in champs for k, _ in c]:
        assert cle in i18n.catalogue("fr") and cle in i18n.catalogue("es"), cle


@pytest.fixture
def tr_dans_gui(monkeypatch):
    """Apporte tr() à gui.py tant que l'import de la tâche 3 n'est pas fusionné (sans effet ensuite)."""
    if not hasattr(gui, "tr"):
        monkeypatch.setattr(gui, "tr", i18n.tr, raising=False)


def test_resume_personnage_identique_en_francais(tr_dans_gui):
    """Le résumé traduit rend, en français, exactement personnages.description_lisible."""
    i18n.definir_langue("fr")
    for description in ("personne:femme,cheveux courts,bleu,peau claire", "personne:homme,barbe,lunettes",
                        "personne:au hasard", "personne:angoisse", "personne:yeux fermes", "personne:triste",
                        "personne:masque,moustache,iroquoise"):
        assert gui.resume_personnage(P, description) == P.description_lisible(description), description


@pytest.mark.skipif(not AFFICHAGE, reason="sans affichage (pas de serveur Tk)")
@pytest.mark.skipif(not GUI_TR, reason="import de tr() apporté par la fusion de la tâche 3")
@pytest.mark.parametrize("code", ["en", "es"])
def test_fenetres_en_es(code, monkeypatch):
    from i18n_lint import CARACTERES_FRANCAIS_SEULS, CARACTERES_NON_ANGLAIS
    from whiteboard.config import Reglages

    reglages = Reglages()
    reglages.langue = code            # champ apporté par la tâche 2 ; posé à la main s'il n'existe pas encore
    monkeypatch.setattr(Reglages, "charger", classmethod(lambda cls, chemin=None: reglages))
    i18n.definir_langue(code)
    app = gui.Application()
    app.withdraw()
    langues = [i18n.tr("System default")] + list(i18n.LANGUES.values())
    try:
        fenetre = gui.FenetreReglages(app)
        fenetre.withdraw()
        biblio = gui.SelecteurIcones(app, lambda source: None)
        biblio.withdraw()

        def listes(widget):
            for enfant in widget.winfo_children():
                if isinstance(enfant, ttk.Combobox):
                    yield enfant
                yield from listes(enfant)

        interdits = CARACTERES_NON_ANGLAIS if code == "en" else CARACTERES_FRANCAIS_SEULS
        trouvees = []
        for fen in (fenetre, biblio):
            for liste in listes(fen):
                valeurs = [str(v) for v in liste["values"]]
                if valeurs == langues:          # noms de langues écrits dans leur propre langue
                    trouvees.append(liste)
                    continue
                slugs = [v for v in valeurs if ("-" in v or ":" in v) and " " not in v]   # identifiants
                assert not _sans([v for v in valeurs if v not in slugs], interdits), (code, valeurs)
        assert len(trouvees) == 1 and str(trouvees[0].get()) == i18n.LANGUES[code]
    finally:
        for fen in app.winfo_children():
            fen.destroy()
        app.destroy()


@pytest.mark.skipif(not AFFICHAGE, reason="sans affichage (pas de serveur Tk)")
@pytest.mark.skipif(not GUI_TR, reason="import de tr() apporté par la fusion de la tâche 3")
def test_bibliotheque_ecrit_les_mots_cles_francais(monkeypatch):
    """Les listes affichent des libellés traduits mais le projet reçoit les mots-clés français et les slugs."""
    from whiteboard.config import Reglages

    reglages = Reglages()
    reglages.langue = "en"
    monkeypatch.setattr(Reglages, "charger", classmethod(lambda cls, chemin=None: reglages))
    i18n.definir_langue("en")
    app = gui.Application()
    app.withdraw()
    try:
        choisi = []
        biblio = gui.SelecteurIcones(app, choisi.append)
        biblio.withdraw()
        biblio.v_genre.set("personne")
        for nom, valeur in (("Gender", "woman"), ("Expression", "happy"), ("Hair", "short hair"), ("Beard", "beard"),
                            ("Accessory", "glasses"), ("Skin", "light skin"), ("Clothing", "blue")):
            biblio.v_p[nom].set(valeur)
        assert biblio._description_perso() == "personne:femme,content,cheveux courts,barbe,lunettes,peau claire,bleu"
        assert biblio.lbl_perso.cget("text") == 'Understood: expression “happy”, hair “short hair”, beard, glasses'
        biblio._choix = "clipart:medaille-d-or"
        biblio.v_pastille.set("Star")
        biblio._valider()
    finally:
        for fen in app.winfo_children():
            fen.destroy()
        app.destroy()


@pytest.mark.skipif(not AFFICHAGE, reason="sans affichage (pas de serveur Tk)")
@pytest.mark.skipif(not GUI_TR, reason="import de tr() apporté par la fusion de la tâche 3")
def test_choix_de_la_langue(monkeypatch):
    """La liste propose « System default » puis les langues ; enregistrer range le code (« » = système) dans les
    réglages et, seulement si la langue a changé, affiche la boîte d'information une fois la fenêtre fermée."""
    from whiteboard.config import Reglages

    def nouvelle():
        r = Reglages()
        r.langue = "fr"
        return r

    reglages = nouvelle()
    monkeypatch.setattr(Reglages, "charger", classmethod(lambda cls, chemin=None: reglages))
    monkeypatch.setattr(Reglages, "enregistrer", lambda self, chemin=None: None)     # jamais le fichier réel
    i18n.definir_langue("fr")
    app = gui.Application()
    app.withdraw()
    boites = []
    monkeypatch.setattr(gui.messagebox, "showinfo",
                        lambda titre, message, **kwargs: boites.append((titre, message, kwargs)))
    try:
        fenetre = gui.FenetreReglages(app)
        fenetre.withdraw()
        assert fenetre.v_langue.get() == "Français"
        fenetre.v_langue.set("Español")
        fenetre._enregistrer()
        assert app.reglages.langue == "es"
        assert boites == [("Langue modifiée", "La nouvelle langue sera utilisée au prochain lancement de "
                                              "l'application.", {"parent": app})]
        fenetre = gui.FenetreReglages(app)
        fenetre.withdraw()
        assert fenetre.v_langue.get() == "Español"
        fenetre._enregistrer()                      # langue inchangée : pas de boîte
        assert app.reglages.langue == "es" and len(boites) == 1
        fenetre = gui.FenetreReglages(app)
        fenetre.withdraw()
        fenetre.v_langue.set("Langue du système")
        fenetre._enregistrer()
        assert app.reglages.langue == "" and len(boites) == 2
    finally:
        app.destroy()
