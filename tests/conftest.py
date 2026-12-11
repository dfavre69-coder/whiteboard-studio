"""Configuration pytest : l'interface est épinglée en français autour de chaque test.

Les tests historiques vérifient des textes français ; ils doivent continuer à passer tels quels,
même sur une machine — ou un serveur d'intégration continue — dont la langue n'est pas le français.
"""
import pytest

from whiteboard import i18n


@pytest.fixture(autouse=True)
def _langue_fr():
    """Passe l'interface en français avant chaque test, et la y remet après (un test peut en changer)."""
    i18n.definir_langue("fr")
    yield
    i18n.definir_langue("fr")
