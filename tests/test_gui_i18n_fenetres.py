"""i18n : fenêtres Réglages et Bibliothèque de visuels — tables d'affichage, listes déroulantes, choix de la langue.

Deux parties :
  · la table personnages.LIBELLES_EN (mots-clés français écrits dans le projet → libellés anglais affichés) et
    les catalogues, vérifiées sans interface ;
  · la construction des deux fenêtres en anglais et en espagnol (Application(langue=code) fixe la langue),
    saute sans affichage.
"""
import tkinter as tk
from tkinter import ttk

import pytest

from whiteboard import i18n
from whiteboard import personnages as P
from whiteboard.vecteur import PASTILLES, categories_cliparts

try:
    from whiteboard import gui
except Exception:  # noqa: BLE001  (tkinter absent)
    gui = None

sans_tk = pytest.mark.skipif(gui is None, reason="Tk indisponible : l'interface ne peut pas être testée")
try:
    tk.Tcl()
    AFFICHAGE = True
except tk.TclError:
    AFFICHAGE = False


def _sans(lst, caracteres):
    return [v for v in lst if any(c in v for c in caracteres)]


@sans_tk
def test_table_des_libelles_couvre_tout():
    """personnages.LIBELLES_EN donne un libellé anglais à chaque mot-clé proposé (CHOIX_*, choix « au hasard » et
    genre, pastilles, catégories de cliparts) ; la traduction française du libellé est le mot-clé : rien ne dépend de
    l'ordre des listes."""
    mots = (set(P.CHOIX_EMOTION) | set(P.CHOIX_COIFFURE) | set(P.CHOIX_PILOSITE) | set(P.CHOIX_ACCESSOIRE)
            | set(P.CHOIX_PEAU) | set(P.CHOIX_VETEMENT))
    champs = gui.choix_personnage(P)
    assert [nom for nom, _ in champs] == ["Gender", "Expression", "Hair", "Beard", "Accessory", "Skin", "Clothing"]
    proposes = {mot for _, choix in champs for _, mot in choix}
    assert mots | {"au hasard", "femme", "homme", "aucun", "aucune"} == proposes
    assert {v for v in gui.PASTILLES_PROPOSEES if v} <= set(PASTILLES)
    pastilles = set(gui.PASTILLES_PROPOSEES)
    assert P.LIBELLES_EN[""] == "No badge" and P.LIBELLES_EN["etoile"] == "Star"
    assert [i18n.tr(P.LIBELLES_EN[n], "fr") for n in gui.PASTILLES_PROPOSEES] == [
        "sans pastille", "ok", "non", "attention", "question", "plus", "moins", "etoile", "coeur", "hausse", "baisse"]
    for mot in mots | proposes | pastilles | set(categories_cliparts()):
        assert mot in P.LIBELLES_EN, mot                     # un mot-clé sans libellé : le défaut est visible ici
        assert i18n.tr(P.LIBELLES_EN[mot], "fr") == (mot or "sans pastille"), mot   # … par le mot-clé
    assert {i18n.tr(P.LIBELLES_EN[cat], "fr") for cat in categories_cliparts()} == set(categories_cliparts())
    cles = [P.LIBELLES_EN[m] for m in mots | proposes | pastilles | set(categories_cliparts())]
    cles += list(gui.VISAGES_EN)
    assert len(cles) == len(set(cles)), "deux mots-clés ont le même libellé"
    for cle in cles:
        assert cle in i18n.catalogue("fr") and cle in i18n.catalogue("es"), cle


@sans_tk
def test_libelles_independants_de_l_ordre_des_listes(monkeypatch):
    """Un mot-clé ajouté en amont s'affiche par son nom (jamais une erreur, jamais le libellé d'un autre) ; une liste
    permutée garde ses libellés (les tables par rang échangeaient « content » et « rieur » sans rien dire)."""
    i18n.definir_langue("en")
    reference = {mot: libelle for _, choix in gui.choix_personnage(P) for libelle, mot in choix}
    originale = list(P.CHOIX_EMOTION)

    def champ(nom):
        return {mot: libelle for libelle, mot in
                dict(next(choix for n, choix in gui.choix_personnage(P) if n == nom)).items()}

    monkeypatch.setattr(P, "CHOIX_EMOTION", [*originale, "serein"])
    expression = champ("Expression")
    assert expression["serein"] == "serein" and expression["content"] == "happy"   # inconnu : affiché tel quel
    monkeypatch.setattr(P, "CHOIX_EMOTION", originale[::-1])
    assert champ("Expression") == {m: reference[m] for m in originale}
    echange = originale[:]
    echange[0], echange[1] = echange[1], echange[0]
    monkeypatch.setattr(P, "CHOIX_EMOTION", echange)
    assert "“happy”" in gui.resume_personnage(P, "personne:content")
    assert "“laughing”" in gui.resume_personnage(P, "personne:rieur")
    monkeypatch.setattr(P, "CHOIX_COIFFURE", [*P.CHOIX_COIFFURE, "banane"])
    assert champ("Hair")["banane"] == "banane"
    assert 'hair “banane”' in gui.resume_personnage(P, "personne:banane")


@sans_tk
def test_resume_personnage_identique_en_francais():
    """Le résumé traduit rend, en français, exactement personnages.description_lisible."""
    i18n.definir_langue("fr")
    for description in ("personne:femme,cheveux courts,bleu,peau claire", "personne:homme,barbe,lunettes",
                        "personne:au hasard", "personne:angoisse", "personne:yeux fermes", "personne:triste",
                        "personne:masque,moustache,iroquoise"):
        assert gui.resume_personnage(P, description) == P.description_lisible(description), description


@pytest.mark.skipif(not AFFICHAGE, reason="sans affichage (pas de serveur Tk)")
@pytest.mark.parametrize("code", ["en", "es"])
def test_fenetres_en_es(code, monkeypatch):
    from i18n_lint import CARACTERES_NON_ANGLAIS
    from whiteboard.config import Reglages

    reglages = Reglages()
    reglages.langue = code
    monkeypatch.setattr(Reglages, "charger", classmethod(lambda cls, chemin=None: reglages))
    app = gui.Application(langue=code)          # option --lang de la CLI
    app.withdraw()
    langues = [i18n.tr("System default")] + list(i18n.LANGUES.values())
    francais, espagnol = set(i18n.catalogue("fr").values()), set(i18n.catalogue("es").values())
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

        trouvees = []
        for fen in (fenetre, biblio):
            for liste in listes(fen):
                valeurs = [str(v) for v in liste["values"]]
                if valeurs == langues:          # noms de langues écrits dans leur propre langue
                    trouvees.append(liste)
                    continue
                slugs = [v for v in valeurs if ("-" in v or ":" in v) and " " not in v]   # identifiants
                if code == "es":
                    # un libellé français uniquement ASCII (« sans pastille », « Annuler ») passerait le contrôle
                    # par caractères : un texte français qui n'est pas aussi espagnol est un défaut
                    assert not [v for v in valeurs if not (v in slugs or v not in francais or v in espagnol)], valeurs
                else:
                    assert not _sans([v for v in valeurs if v not in slugs], CARACTERES_NON_ANGLAIS), (code, valeurs)
        assert len(trouvees) == 1 and str(trouvees[0].get()) == i18n.LANGUES[code]
    finally:
        for fen in app.winfo_children():
            fen.destroy()
        app.destroy()


@pytest.mark.skipif(not AFFICHAGE, reason="sans affichage (pas de serveur Tk)")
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
        assert choisi == ["clipart:medaille-d-or+etoile"]      # le slug écrit dans le projet, jamais un libellé
    finally:
        for fen in app.winfo_children():
            fen.destroy()
        app.destroy()


@pytest.mark.skipif(not AFFICHAGE, reason="sans affichage (pas de serveur Tk)")
def test_categorie_affichee_envoyee_en_francais(monkeypatch):
    """La liste des catégories affiche des libellés traduits ; la recherche reçoit la catégorie française des données
    (jamais le libellé affiché), « Toutes les categories » → vide."""
    from whiteboard.config import Reglages

    reglages = Reglages()
    reglages.langue = "en"
    monkeypatch.setattr(Reglages, "charger", classmethod(lambda cls, chemin=None: reglages))
    app = gui.Application(langue="en")
    app.withdraw()
    recues = []

    def chercher(requete, categorie="", limite=0):
        recues.append((requete, categorie, limite))
        return []

    try:
        biblio = gui.SelecteurIcones(app, lambda source: None)
        biblio.withdraw()
        if biblio._job:
            biblio.after_cancel(biblio._job)
            biblio._job = None
        biblio.GENRES = {**gui.SelecteurIcones.GENRES,                      # recherche remplacée par un enregistreur
                         "clipart": ("Color cliparts", gui.PREFIXE_CLIPART, chercher, categories_cliparts,
                                     gui.vignette_clipart)}
        categories = categories_cliparts()
        assert [str(v) for v in biblio.combo_cat["values"]] == [i18n.tr("All categories")] + [
            i18n.tr(P.LIBELLES_EN[cat]) for cat in categories]
        for cat in categories:
            biblio.v_cat.set(i18n.tr(P.LIBELLES_EN[cat]))                    # ce que l'utilisateur choisit dans la liste
            biblio.v_req.set("chat")
            biblio._rechercher()
            assert recues[-1] == ("chat", cat, biblio.MAX)
        biblio.v_cat.set(i18n.tr("All categories"))
        biblio._rechercher()
        assert recues[-1][1] == ""
        assert all(c in categories for _, c, _ in recues[:-1])              # des catégories françaises, jamais des libellés
        if biblio._job:
            biblio.after_cancel(biblio._job)                                   # la recherche différée ne tournera pas sur une fenêtre fermée
    finally:
        biblio.destroy()
        app.destroy()


@pytest.mark.skipif(not AFFICHAGE, reason="sans affichage (pas de serveur Tk)")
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


@pytest.mark.skipif(not AFFICHAGE, reason="sans affichage (pas de serveur Tk)")
@pytest.mark.parametrize("interface,projet", [("fr", "fr"), ("en", "en"), ("en", "fr"), ("fr", "en")])
def test_style_commun_suit_la_langue_du_projet(interface, projet, monkeypatch):
    """« Style commun » des illustrations : le style par défaut y est écrit dans la langue du projet (la valeur du
    catalogue de cette langue, plus jamais la source anglaise pour tous), quelle que soit la langue de l'interface ;
    l'utilisateur qui le garde tel quel n'écrit rien dans les réglages (un « défaut » enregistré comme style
    personnel serait montré à tous les projets, dans toutes les langues). Un style personnel, lui, est montré tel
    quel ; le texte par défaut remis dans le champ le retire."""
    from whiteboard import illustrations as I
    from whiteboard.config import Reglages
    from whiteboard.projet import Projet, Scene

    reglages = Reglages()
    monkeypatch.setattr(Reglages, "charger", classmethod(lambda cls, chemin=None: reglages))
    ecrits = []
    monkeypatch.setattr(Reglages, "enregistrer", lambda self, chemin=None: ecrits.append(self.style_illustrations))
    app = gui.Application(langue=interface)
    app.withdraw()
    try:
        app.projet = Projet(scenes=[Scene(modele="titre", titre="Le thé", narration="Histoire du thé.")], langue=projet)
        fenetre = gui.FenetreIllustrations(app)
        fenetre.withdraw()
        defaut = i18n.catalogue(projet).get(I.STYLE_PAR_DEFAUT, I.STYLE_PAR_DEFAUT)   # anglais : la clé elle-même
        assert fenetre._style() == defaut == I.style_par_defaut(projet)
        assert defaut.startswith("Illustration au style « vectoriel plat »") == (projet == "fr")
        assert (defaut == I.STYLE_PAR_DEFAUT) == (projet == "en")
        fenetre._preparer()                                        # le style affiché, conservé tel quel
        assert defaut in fenetre._prompts[0]                       # ce que l'utilisateur voit part dans le prompt
        assert app.reglages.style_illustrations == "" and ecrits == []
        fenetre.t_style.delete("1.0", "end")
        fenetre.t_style.insert("1.0", "Aquarelle, papier grain")   # un style personnel : montré tel quel, enregistré
        fenetre._preparer()
        assert "Aquarelle, papier grain" in fenetre._prompts[0]
        assert app.reglages.style_illustrations == "Aquarelle, papier grain" and ecrits == ["Aquarelle, papier grain"]
        fenetre.destroy()
        fenetre = gui.FenetreIllustrations(app)                    # fenêtre rouverte : le style personnel passe avant
        fenetre.withdraw()
        assert fenetre._style() == "Aquarelle, papier grain"
        fenetre.t_style.delete("1.0", "end")
        fenetre.t_style.insert("1.0", defaut)                      # le texte par défaut remis : plus de style personnel
        fenetre._preparer()
        assert app.reglages.style_illustrations == "" and ecrits[-1] == ""
    finally:
        for fen in app.winfo_children():
            fen.destroy()
        app.destroy()
