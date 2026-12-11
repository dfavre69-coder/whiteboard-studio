"""Configuration pytest : l'interface est épinglée en français autour de chaque test.

Les tests historiques vérifient des textes français ; ils doivent continuer à passer tels quels,
même sur une machine — ou un serveur d'intégration continue — dont la langue n'est pas le français.
"""
import pytest

from whiteboard import i18n


@pytest.fixture(autouse=True)
def _langue_fr(monkeypatch):
    """Passe l'interface en français avant chaque test, et la y remet après (un test peut en changer).

    La langue du système aussi : l'application la relit au démarrage (réglage « langue » vide) et l'applique,
    écrasant definir_langue() ; sans cela, les tests dépendraient de la langue de la machine."""
    monkeypatch.setenv("LC_ALL", "fr_FR.UTF-8")     # première variable consultée par i18n.langue_systeme()
    i18n.definir_langue("fr")
    yield
    i18n.definir_langue("fr")
