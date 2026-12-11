"""Langue du projet : Projet.langue, persistée dans le JSON, prise sur l'interface à la création d'un projet
(ou héritée du projet de départ), et seule langue des textes que le rendu ajoute — jamais celle de l'interface."""
import json

from whiteboard import ia, i18n, modeles, rendu
from whiteboard.demo import creer_demo
from whiteboard.projet import Projet, Scene


def _reponse_ia_minimale() -> str:
    return json.dumps({"scenes": [{"modele": "libre", "titre": "Une idée", "texte": "Une phrase",
                                   "narration": "Une narration."}]})


def test_projet_langue_defaut_et_json(tmp_path):
    assert Projet().langue == "fr"
    f = tmp_path / "projet.json"
    f.write_text(json.dumps({"largeur": 1280, "scenes": [{"titre": "Sans langue"}]}), encoding="utf-8")
    assert Projet.charger(f).langue == "fr"            # fichier d'avant la langue : français, sans rien changer
    p = Projet()
    p.langue = "es"
    p.enregistrer(f)
    assert Projet.charger(f).langue == "es"


def test_nouveau_projet_prend_la_langue():
    i18n.definir_langue("en")
    assert Projet(scenes=[Scene()], langue=i18n.langue_courante()).langue == "en"


def test_rendu_ignore_la_langue_de_interface(monkeypatch):
    i18n.definir_langue("en")
    p = Projet(scenes=[Scene(modele="fin", titre="Merci")], langue="fr")
    vues = []
    originale = modeles.FONCTIONS["fin"]

    def espion(fab, scene):
        vues.append(i18n.langue_courante())
        return originale(fab, scene)

    monkeypatch.setitem(modeles.FONCTIONS, "fin", espion)   # le dictionnaire, pas l'attribut du module
    rendu.preparer_scene(p, p.scenes[0])
    assert vues == ["fr"]
    assert i18n.langue_courante() == "en"                   # le contexte est refermé en sortie


def test_regler_short_garde_la_langue():
    assert ia.regler_short(Projet(langue="es", scenes=[])).langue == "es"


def test_projet_depuis_ia_langue():
    i18n.definir_langue("en")
    assert ia.projet_depuis_ia(_reponse_ia_minimale())[0].langue == "en"            # nouveau projet : l'interface
    assert ia.projet_depuis_ia(_reponse_ia_minimale(), Projet(langue="fr", scenes=[]))[0].langue == "fr"
    assert ia.projet_depuis_ia(_reponse_ia_minimale(), Projet(langue="es", scenes=[]))[0].langue == "es"


def test_creer_demo_langue(tmp_path):
    i18n.definir_langue("es")
    assert json.loads(creer_demo(tmp_path / "d").read_text(encoding="utf-8"))["langue"] == "es"
