"""Claude et ChatGPT par abonnement : testés avec de faux programmes « claude » et « codex »."""
import json
import os
import stat
import sys
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

from whiteboard import forfait
from whiteboard import illustrations as I
from whiteboard.cli import main
from whiteboard.config import Reglages
from whiteboard.ia import projet_depuis_ia
from whiteboard.projet import Projet, Scene

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="faux programmes écrits pour un shell POSIX")

SCENARIO = {
    "titre_video": "Le thé",
    "scenes": [
        {"modele": "titre", "titre": "Le thé", "texte": "Une histoire", "image": "clipart:ampoule",
         "narration": "Voici l'histoire du thé."},
        {"modele": "libre", "titre": "Les origines", "texte": "En Chine", "image": "",
         "narration": "Tout commence en Chine."},
    ],
}

FAUX_CLAUDE = r'''#!{py}
import json, os, sys
entree = sys.stdin.read()
mode = os.environ.get("FAUX_MODE", "ok")
with open(os.environ["FAUX_TRACE"], "w", encoding="utf-8") as f:
    json.dump({{"args": sys.argv[1:], "entree": entree, "cle_api": "ANTHROPIC_API_KEY" in os.environ,
               "dossier": os.getcwd()}}, f)
if mode == "connexion":
    print(json.dumps({{"type": "result", "subtype": "success", "is_error": True,
                      "result": "Invalid API key · Please run /login"}}))
    sys.exit(1)
if mode == "lent":
    import time; time.sleep(30)
print(json.dumps({{"type": "result", "subtype": "success", "is_error": False,
                  "result": os.environ.get("FAUX_REPONSE", "OK")}}))
'''

FAUX_CODEX = r'''#!{py}
import json, os, re, sys
from PIL import Image
args = sys.argv[1:]
mode = os.environ.get("FAUX_MODE", "ok")
if args[:2] == ["login", "status"]:
    print("Logged in using ChatGPT" if mode != "connexion" else "Not logged in")
    sys.exit(0 if mode != "connexion" else 1)
if args[:1] == ["--version"]:
    print("codex-cli 9.9.9"); sys.exit(0)
assert args[0] == "exec" and args[-1] == "-", args
dossier = args[args.index("-C") + 1]
prompt = sys.stdin.read()
with open(os.environ["FAUX_TRACE"], "a", encoding="utf-8") as f:
    f.write(json.dumps({{"args": args, "cle_api": "OPENAI_API_KEY" in os.environ, "prompt": prompt}}) + "\n")
if mode == "connexion":
    print("Error: not logged in. Run `codex login`.", file=sys.stderr); sys.exit(1)
if mode == "rien":
    print("Je n'ai pas pu générer l'image."); sys.exit(0)
nom = re.search(r"« (illus_\d+\.png) »", prompt).group(1)
if mode == "autre_nom":
    nom = "image_generee.png"
Image.new("RGB", (64, 64), (200, 40, 40)).save(os.path.join(dossier, nom))
print("FAIT")
'''


def _programme(dossier: Path, nom: str, modele: str) -> Path:
    chemin = dossier / nom
    chemin.write_text(modele.format(py=sys.executable), encoding="utf-8")
    chemin.chmod(chemin.stat().st_mode | stat.S_IEXEC)
    return chemin


@pytest.fixture
def faux(tmp_path, monkeypatch):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    trace = tmp_path / "trace.json"
    monkeypatch.setenv("FAUX_TRACE", str(trace))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ne-doit-pas-servir")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-ne-doit-pas-servir")
    r = Reglages(claude_commande=str(_programme(bin_, "claude", FAUX_CLAUDE)),
                 codex_commande=str(_programme(bin_, "codex", FAUX_CODEX)))
    return r, trace


def test_claude_redige_le_scenario_sans_cle_api(faux, monkeypatch):
    r, trace = faux
    r.claude_modele = "sonnet"
    monkeypatch.setenv("FAUX_REPONSE", json.dumps(SCENARIO))
    reponse = forfait.generer_claude("PROMPT DU SCÉNARIO", r)
    projet, _ = projet_depuis_ia(reponse)
    assert [s.titre for s in projet.scenes] == ["Le thé", "Les origines"]
    t = json.loads(trace.read_text(encoding="utf-8"))
    assert t["entree"] == "PROMPT DU SCÉNARIO"          # prompt transmis par l'entrée standard
    assert t["args"] == ["-p", "--output-format", "json", "--model", "sonnet"]
    assert t["cle_api"] is False                           # l'abonnement, jamais l'API
    assert not Path(t["dossier"]).exists()                 # dossier de travail vide, supprimé ensuite


def test_claude_non_connecte(faux, monkeypatch):
    r, _ = faux
    monkeypatch.setenv("FAUX_MODE", "connexion")
    with pytest.raises(forfait.ErreurForfait) as e:
        forfait.generer_claude("x", r)
    assert e.value.bloquante and "abonnement" in str(e.value)


def test_claude_peut_etre_arrete(faux, monkeypatch):
    r, _ = faux
    monkeypatch.setenv("FAUX_MODE", "lent")
    arret = threading.Event()
    threading.Timer(1.0, arret.set).start()
    debut = time.monotonic()
    with pytest.raises(forfait.Arrete):
        forfait.generer_claude("x", r, arret=arret)
    assert time.monotonic() - debut < 10


def test_outil_introuvable(tmp_path):
    r = Reglages(claude_commande=str(tmp_path / "absent"), codex_commande=str(tmp_path / "absent"))
    with pytest.raises(forfait.ErreurForfait) as e:
        forfait.generer_claude("x", r)
    assert e.value.bloquante and "install.bat" in str(e.value)


def test_lire_reponse_claude_formats():
    ok = forfait.Sortie(0, json.dumps([{"type": "system"}, {"type": "result", "result": "{}", "is_error": False}]), "")
    assert forfait.lire_reponse_claude(ok) == "{}"
    assert forfait.lire_reponse_claude(forfait.Sortie(0, "réponse brute", "")) == "réponse brute"
    limite = forfait.Sortie(1, json.dumps({"type": "result", "is_error": True, "result": "Usage limit reached"}), "")
    with pytest.raises(forfait.ErreurForfait, match="Limite"):
        forfait.lire_reponse_claude(limite)


def _projet(tmp_path) -> Path:
    p = Projet(scenes=[Scene(modele="titre", titre="Le thé", narration="Voici l'histoire du thé."),
                       Scene(modele="personnage", image="personne:femme"),
                       Scene(modele="libre", titre="Les origines", narration="Tout commence en Chine.")])
    chemin = tmp_path / "projet" / "the.json"
    chemin.parent.mkdir()
    p.enregistrer(chemin)
    return chemin


def test_prompt_image_unique():
    p = Projet(scenes=[Scene(modele="libre", titre="Les origines", narration="Tout commence en Chine.")])
    d = I.preparer(p, [0])[0]
    texte = I.prompt_image(p, d)
    assert "« illus_01.png »" in texte and "$imagegen" in texte
    assert "zip" not in texte.lower()                      # pas de livraison en zip
    assert "Tout commence en Chine." in texte and "Aucun texte" in texte


def test_codex_dessine_et_rattache(faux, tmp_path, capsys):
    r, trace = faux
    r.enregistrer(tmp_path / "config.json")
    chemin = _projet(tmp_path)
    from whiteboard import config
    ancien = config.FICHIER_CONFIG
    config.FICHIER_CONFIG = tmp_path / "config.json"
    try:
        assert main(["dessiner", str(chemin)]) == 0
        p = Projet.charger(chemin)
        dossier = chemin.parent / "the_illustrations"
        assert Path(p.scenes[0].image) == dossier / "illus_01.png"
        assert Path(p.scenes[2].image) == dossier / "illus_02.png"
        assert Image.open(p.scenes[0].image).size == (64, 64)
        assert not (dossier / "_codex").exists()           # dossiers de travail nettoyés
        appels = [json.loads(l) for l in trace.read_text(encoding="utf-8").splitlines()]
        assert len(appels) == 2 and not any(a["cle_api"] for a in appels)
        assert "--skip-git-repo-check" in appels[0]["args"]
        # Seconde fois : rien à refaire
        trace.unlink()
        assert main(["dessiner", str(chemin)]) == 0
        assert not trace.exists()
    finally:
        config.FICHIER_CONFIG = ancien


def test_codex_nom_imprevu_et_echecs(faux, tmp_path, monkeypatch):
    r, _ = faux
    dossier = tmp_path / "illus"
    demandes = [forfait.Demande("illus_01", "scène 1", "dessine « illus_01.png »"),
                forfait.Demande("illus_02", "scène 2", "dessine « illus_02.png »")]
    monkeypatch.setenv("FAUX_MODE", "autre_nom")
    images, problemes = forfait.generer_illustrations(demandes, dossier, r)
    assert [i.name for i in images] == ["illus_01.png", "illus_02.png"] and not problemes

    monkeypatch.setenv("FAUX_MODE", "rien")
    images, problemes = forfait.generer_illustrations(demandes, dossier / "b", r)
    assert images == [] and len(problemes) == 2 and "aucune image" in problemes[0]

    monkeypatch.setenv("FAUX_MODE", "connexion")
    images, problemes = forfait.generer_illustrations(demandes, dossier / "c", r)
    assert images == [] and "codex login" in problemes[0] and "non tentée" in problemes[1]


def test_verifications(faux, monkeypatch):
    r, _ = faux
    assert "connecté" in forfait.verifier_claude(r)
    assert "9.9.9" in forfait.verifier_codex(r)
    monkeypatch.setenv("FAUX_MODE", "connexion")
    with pytest.raises(forfait.ErreurForfait):
        forfait.verifier_codex(r)


def test_script_npm_sans_extension_remplace_par_cmd(tmp_path):
    # npm sous Windows : « codex » (script Linux), « codex.cmd », « codex.ps1 »
    for nom in ("codex", "codex.cmd", "codex.ps1"):
        (tmp_path / nom).write_text("x")
    assert forfait.executable_windows(str(tmp_path / "codex"), windows=True) == str(tmp_path / "codex.cmd")
    (tmp_path / "codex.exe").write_text("x")
    assert forfait.executable_windows(str(tmp_path / "codex"), windows=True) == str(tmp_path / "codex.exe")
    assert forfait.executable_windows(str(tmp_path / "codex.cmd"), windows=True) == str(tmp_path / "codex.cmd")
    assert forfait.executable_windows(str(tmp_path / "codex"), windows=False) == str(tmp_path / "codex")


def test_environnement_retire_les_cles(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("AUTRE", "y")
    env = forfait.environnement(forfait.CLES_API_CODEX)
    assert "OPENAI_API_KEY" not in env and env["AUTRE"] == "y"
    assert os.environ["OPENAI_API_KEY"] == "x"             # l'environnement du logiciel est intact
