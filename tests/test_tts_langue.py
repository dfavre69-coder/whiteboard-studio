"""Langue de la voix off : réglage vide = langue du projet (résolue au moment de générer : empreinte, travail
envoyé à Qwen3-TTS). Un réglage explicite — dont le « French » de tout config.json existant — fait foi."""
import json
import sys

from whiteboard import tts
from whiteboard.config import Reglages
from whiteboard.projet import Projet, Scene

# Empreinte de « x » avec les réglages d'avant (tts_langue = « French » par défaut, autres réglages inchangés) :
# les voix off déjà générées des utilisateurs actuels doivent rester reconnues comme à jour.
EMPREINTE_HERITEE = "c975c0d7967a88cb"

FAUX_QWEN_VOIX = '''
import json, os
import numpy as np

def _noter(evt):
    with open(os.environ["FAUX_JOURNAL"], "a", encoding="utf-8") as f:
        f.write(json.dumps(evt) + "\\n")

class _M: tts_model_type = "custom_voice"
class Qwen3TTSModel:
    model = _M()
    @classmethod
    def from_pretrained(cls, nom, **kw): return cls()
    @classmethod
    def get_supported_speakers(cls): return ["ryan", "serena", "vivian"]
    def generate_custom_voice(self, text, speaker, language, instruct=None, **kw):
        _noter({"langues": language, "locuteurs": speaker})
        return [np.zeros(240, dtype=np.float32) for _ in text], 24000
'''
FAUX_TORCH = '''
bfloat16 = float16 = float32 = "f"
class cuda:
    @staticmethod
    def is_available(): return False
    @staticmethod
    def empty_cache(): pass
'''
FAUX_SF = '''
import numpy as np
def write(chemin, audio, sr):
    np.asarray(audio).tofile(chemin)
'''


def test_langue_tts(tmp_path, monkeypatch):
    r = Reglages(tts_langue="")
    assert tts.langue_tts(r, Projet(langue="es")) == "Spanish"
    assert tts.langue_tts(r, Projet(langue="fr")) == "French"
    assert tts.langue_tts(r, Projet(langue="en")) == "English"
    assert tts.langue_tts(Reglages(tts_langue="French"), Projet(langue="en")) == "French"   # choix explicite conservé

    # Le travail reçu par tts_worker.py porte la langue résolue ; sans locuteur choisi, le premier locuteur du modèle.
    for nom, code in (("qwen_tts", FAUX_QWEN_VOIX), ("torch", FAUX_TORCH), ("soundfile", FAUX_SF)):
        (tmp_path / "site" / nom).mkdir(parents=True)
        (tmp_path / "site" / nom / "__init__.py").write_text(code, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "site"))
    journal = tmp_path / "journal.jsonl"
    monkeypatch.setenv("FAUX_JOURNAL", str(journal))
    r = Reglages(tts_python=sys.executable, tts_modele="Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", tts_langue="")

    def travaux():
        return [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines()] if journal.exists() else []

    phrases = [tts.Phrase("Una escena.", str(tmp_path / "voix" / "01.wav"), 0)]
    tts.generer(phrases, r, persistant=False, projet=Projet(langue="es"))
    r.tts_locuteur = "Vivian"
    tts.generer(phrases, r, persistant=False, projet=Projet(langue="fr"))
    assert [t for t in travaux() if "langues" in t] == [{"langues": ["Spanish"], "locuteurs": ["ryan"]},
                                                        {"langues": ["French"], "locuteurs": ["Vivian"]}]


def test_langue_tts_dans_empreinte(tmp_path):
    texte = Scene(narration="x").narration
    r = Reglages(tts_langue="")
    fr, es = Projet(langue="fr"), Projet(langue="es")
    assert tts.empreinte(texte, r, projet=fr) == tts.empreinte("  x ", r, projet=Projet(langue="fr"))
    assert tts.empreinte(texte, r, projet=fr) != tts.empreinte(texte, r, projet=es)
    assert tts.empreinte(texte, r, projet=es) == tts.empreinte(texte, Reglages(tts_langue="Spanish"), projet=fr)
    r.tts_langue = "French"     # choix explicite : même empreinte quel que soit le projet
    assert tts.empreinte(texte, r, projet=fr) == tts.empreinte(texte, r, projet=es)
    # Utilisateurs actuels : config.json avec « French », ou réglage vide sur un projet français → rien à regénérer.
    assert tts.empreinte(texte, Reglages(tts_langue="French")) == EMPREINTE_HERITEE
    assert tts.empreinte(texte, Reglages(), projet=fr) == EMPREINTE_HERITEE
    assert tts.empreinte(texte, Reglages()) == EMPREINTE_HERITEE   # sans projet : français, comme avant


def test_reglages_tts_langue_defaut(tmp_path):
    assert Reglages().tts_langue == ""
    f = tmp_path / "config.json"
    f.write_text(json.dumps({"tts_langue": "French", "tts_locuteur": "Serena"}), encoding="utf-8")
    assert Reglages.charger(f).tts_langue == "French"
    Reglages(tts_langue="").enregistrer(f)
    assert json.loads(f.read_text(encoding="utf-8"))["tts_langue"] == ""
