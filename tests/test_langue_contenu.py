"""Langue du contenu : échantillons de scènes, fin de vidéo, titres de repli, analyse des nombres, des proportions
et des citations, projet de démonstration et fiche de publication suivent la langue du projet — jamais celle de
l'interface. Les slugs de visuels (``clipart:…``, ``personne:…``) restent en français dans toutes les langues."""
import json
import re

import pytest

from whiteboard import i18n, modeles, publication, rendu
from whiteboard.demo import creer_demo
from whiteboard.projet import Projet, Scene
from i18n_lint import CARACTERES_FRANCAIS_SEULS, CARACTERES_NON_ANGLAIS

LANGUES = ("en", "fr", "es")
TITRE_FICHE = "TITLE (choose, 60 characters max.)"

# Français d'origine (titre, texte) : le contenu français reste, octet pour octet, celui de l'auteur.
ECHANTILLONS_FR = {
    "fin": ("Merci d'avoir regardé !", ""),
    "proportion": ("1 sur 4", "des Français pratique un instrument de musique"),
    "accroche": ("Personne ne vous dit ça", "et pourtant tout en dépend"),
    "etapes": ("Comment ça marche", "[bulb] L'idée\n[tools] La fabrication\n[rocket] Le lancement"),
    "liste": ("Les 3 règles d'or", "Être curieux\nPratiquer chaque jour\nPartager ce qu'on apprend"),
    "graphique": ("Abonnés de la chaîne", "2023 : 1 200\n2024 : 3 500\n2025 : 8 900"),
    "comparaison": ("Avant / Après", "[mood-sad] Avant : tout à la main\n[mood-happy] Après : automatisé"),
}
ACTIONS_FIN_FR = "[clipart:cloche] Abonnez-vous\n[clipart:pouce-vers-le-haut] J'aime\n[clipart:bulle-de-parole] Commentez"
ACTION_FIN_SHORT_FR = "[clipart:bulle-de-parole] Dites-le en commentaire"
LIBELLES_FR = {"fin": ("Fin de vidéo", "Message de fin"), "titre": ("Titre de chapitre", "Grand titre"),
                "proportion": ("Proportion en pictogrammes", "La proportion (ex. 3 sur 10, ou 30 %)")}
SLUGS_FIN = ("[clipart:cloche]", "[clipart:pouce-vers-le-haut]", "[clipart:bulle-de-parole]")


def _sans_visuels(texte: str) -> str:
    """Texte sans ses références de visuels « [clipart:…] », « [personne:…] » : les slugs ne se traduisent pas."""
    return re.sub(r"\[[^\]]*\]", "", texte)


def _est_dans_la_langue(texte: str, code: str) -> bool:
    """Anglais : aucun caractère non anglais ; espagnol : aucun caractère du français seul (les slugs sont retirés
    avant). Le français, lui, se vérifie par les échantillons dorés ci-dessus et ci-dessous."""
    texte = _sans_visuels(texte)
    if code == "en":
        return not any(c in texte for c in CARACTERES_NON_ANGLAIS)
    if code == "es":
        return not any(c in texte for c in CARACTERES_FRANCAIS_SEULS)
    return True


DEMO_TITRES_FR = ["Une idée en 3 étapes", "", "1. Avoir l'idée", "2. Construire", "3. Lancer", "Seule ou en équipe ?",
                  "Utilisateurs (exemple)", "Le calendrier", "À retenir", "Merci d'avoir regardé !"]
DEMO_TEXTES_FR = [
    "La méthode expliquée simplement",
    "[clipart:ampoule] Et si je lançais mon projet ?",
    "Tout commence par une étincelle",
    "[clipart:crayon] Dessiner\n[clipart:boite-a-outils] Assembler\n[clipart:coche] Tester",
    "Et le projet décolle !",
    "[personne:femme,lunettes,bleu,débordée] Seule\n[personne:femme,lunettes,bleu,heureuse] En équipe",
    "Mois 1 : 120\nMois 2 : 450\nMois 3 : 1 300",
    "[clipart:ampoule] Janvier : l'idée\n[clipart:boite-a-outils] Mars : le prototype\n[clipart:fusee] Juin : le lancement",
    "[clipart:dans-le-mille+ok] Partir d'un vrai problème\n[clipart:telephone-portable+non] Éviter les distractions\n"
    "[clipart:coeur-rouge] Garder le plaisir",
    "",
]


ACCESSEURS = ("libelle", "description", "aide_titre", "aide_texte")


@pytest.mark.parametrize("code", LANGUES)
def test_fin_et_exemples(code):
    """L'échantillon de chaque modèle, ce que l'interface en affiche et la fin de vidéo sont dans la langue demandée ;
    en français, ce sont les textes d'origine."""
    with i18n.langue_contenu(code):
        fin = modeles.scene_exemple("fin", code)
        if code == "fr":
            assert fin.titre == "Merci d'avoir regardé !"
        else:
            assert _est_dans_la_langue(fin.titre, code) and fin.titre != "Merci d'avoir regardé !"
        for modele, info in modeles.MODELES.items():
            exemple = modeles.scene_exemple(modele, code)
            assert exemple.modele == modele
            assert exemple.image == info.exemple.get("image", "")          # un visuel (slug, fichier) n'est jamais traduit
            for champ in ("titre", "texte"):
                if info.exemple.get(champ):
                    assert _est_dans_la_langue(getattr(exemple, champ), code), (modele, champ, getattr(exemple, champ))
            for nom in ACCESSEURS:
                assert _est_dans_la_langue(getattr(modeles, nom)(info), code), (modele, nom, getattr(modeles, nom)(info))
            if code == "fr" and modele in ECHANTILLONS_FR:
                assert (exemple.titre, exemple.texte) == ECHANTILLONS_FR[modele]
            if code == "fr" and modele in LIBELLES_FR:
                assert (modeles.libelle(info), modeles.aide_titre(info)) == LIBELLES_FR[modele]
            if code == "fr" and modele == "personnage":
                assert exemple.texte == "Et si on automatisait tout ça ?"
        if code != "en":
            # les textes des modèles ne sont pas des clés littérales de tr() : parité fr/es vérifiée ici — chaque
            # source anglaise est une clé du catalogue, donc rien ne retombe silencieusement sur l'anglais
            cles = {getattr(info, nom) for info in modeles.MODELES.values() for nom in ACCESSEURS}
            cles |= {v for info in modeles.MODELES.values() for k, v in info.exemple.items() if k != "image" and v}
            cles |= {"Subscribe", "Like", "Comment", "Tell me in the comments", "Step", "Thanks!",
                     "(add lines “Label: value”)", "{x} out of {y}", "“{texte}”"}
            assert cles <= set(i18n.catalogue(code)), sorted(cles - set(i18n.catalogue(code)))
        actions = modeles.actions_fin(langue=code)
        assert all(slug in actions for slug in SLUGS_FIN)
        if code == "fr":
            assert actions == ACTIONS_FIN_FR
        else:
            assert _est_dans_la_langue(actions, code) and actions != ACTIONS_FIN_FR
        courte = modeles.actions_fin(courte=True, langue=code)
        assert courte.startswith("[clipart:bulle-de-parole] ") and courte.count("\n") == 0
        if code == "fr":
            assert courte == ACTION_FIN_SHORT_FR
        else:
            assert courte != ACTION_FIN_SHORT_FR and _est_dans_la_langue(courte, code)


def test_proportion_toutes_langues():
    for t in ("1 sur 4", "1 out of 4", "1 de 4", "1 en 4", "1/4"):
        assert modeles.analyser_proportion(t, "") == (1, 4), t
    assert modeles.analyser_proportion("3 personnes sur 10", "") == (3, 10)      # forme d'origine, toujours comprise
    assert modeles.analyser_proportion("", "3 sur 10 personnes") == (3, 10)
    assert modeles.analyser_proportion("", "Taux : 2/3") == (2, 3)
    # les pourcentages restent sur le chemin de code existant (modele_proportion), hors analyser_proportion
    assert modeles.analyser_proportion("30 %", "") is None
    assert modeles.analyser_proportion("", "25 %") is None
    assert modeles.analyser_proportion("Sans chiffre", "aucun") is None


def test_nombres_toutes_langues():
    nombre = modeles._nombre
    assert nombre("1 200", "fr") == 1200
    assert nombre("1\u202f200", "fr") == 1200
    assert nombre("1\u00a0200", "fr") == 1200
    assert nombre("3,5", "fr") == 3.5
    assert nombre("1,200", "en") == 1200
    assert nombre("3.5", "en") == 3.5
    assert nombre("1.200", "es") == 1200
    assert nombre("3,5", "es") == 3.5
    assert nombre("87", "fr") == 87
    assert nombre("87 %", "en") == 87
    assert nombre("-2,5 %", "fr") == -2.5
    assert nombre("rien", "fr") is None
    assert nombre("") is None
    # sans langue donnée : celle en service (le contexte de contenu du projet)
    with i18n.langue_contenu("en"):
        assert nombre("1,200") == 1200
    with i18n.langue_contenu("fr"):
        assert nombre("1,200") == 1.2 and nombre("1 200") == 1200
    with i18n.langue_contenu("es"):
        assert nombre("1.200") == 1200 and nombre("2,5") == 2.5
    i18n.definir_langue("en")                      # hors contexte : la langue de l'interface
    assert nombre("1,200") == 1200


def test_citation_guillemets():
    p = Projet()
    for texte in ("« Une phrase »", "Une phrase", "\u201cUne phrase\u201d", '"Une phrase"'):
        sp = rendu.preparer_scene(p, Scene(modele="citation", titre="Quelqu'un", texte=texte))
        assert len(sp.elements) >= 1 and sp.etapes, texte


@pytest.mark.parametrize("code", LANGUES)
def test_demo_et_fiche(code, tmp_path):
    with i18n.langue_contenu(code):
        chemin = creer_demo(tmp_path / "d", code)
        assert json.loads(chemin.read_text(encoding="utf-8"))["langue"] == code
        projet = Projet.charger(chemin)
        assert len(projet.scenes) == 10
        for scene in projet.scenes:
            for champ in ("titre", "texte"):
                texte = getattr(scene, champ)
                if texte:
                    assert _est_dans_la_langue(texte, code), (scene.modele, champ, texte)
        # les mots-clés de personnage (slugs) ne se traduisent pas
        assert projet.scenes[1].image == "personne:femme,pensive,lunettes,bleu"
        assert projet.scenes[1].texte.startswith("[clipart:ampoule] ")
        if code == "fr":
            assert [sc.titre for sc in projet.scenes] == DEMO_TITRES_FR
            assert [sc.texte for sc in projet.scenes] == DEMO_TEXTES_FR
        else:
            assert [sc.titre for sc in projet.scenes] != DEMO_TITRES_FR
        pub = {"titres_youtube": ["Un titre"], "description": "Une description", "hashtags": ["#tag"],
               "texte_miniature": "Texte", "commentaire_epingle": "Un commentaire"}
        fiche = publication.texte_publication(Projet(langue=code, publication=pub))
        assert fiche.startswith(i18n.tr(TITRE_FICHE, code) + "\n  1. Un titre\n")
        if code == "fr":
            assert fiche.startswith("TITRE (choisir, 60 caractères max.)\n  1. Un titre\n")
            sans = publication.texte_publication(Projet(langue=code))
            assert sans.startswith("TITRE (choisir, 60 caractères max.)\n  1. Ma vidéo\n")
            assert "(à compléter)" in sans
