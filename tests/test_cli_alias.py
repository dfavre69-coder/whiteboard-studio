"""CLI : les sous-commandes et options anglaises sont des alias des françaises.

Chaque syntaxe anglaise est comparée à sa jumelle française : même code de sortie, mêmes fichiers produits.
Les outils extérieurs sont imités par les « faux » de test_forfait.py (programmes claude et codex) et de
test_comfyui.py (serveur ComfyUI), ou contournés (tts.generer remplacé)."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from unittest import mock

import pytest

from test_cli_langue import _une_ligne
from test_comfyui import SCENARIO, _faux_comfyui, _projet as _projet_comfyui, _reglages as _reglages_comfyui, \
    faux as faux_comfyui
from test_forfait import _projet as _projet_codex, faux as faux_codex
from test_whiteboard import REPONSE_IA
from whiteboard import comfyui as C, config, forfait, ia, ollama, publication as P, tts
from whiteboard.cli import main
from whiteboard.config import Reglages
from whiteboard.projet import Projet, Scene
from whiteboard.video import duree_audio

posix = pytest.mark.skipif(sys.platform == "win32", reason="faux programmes écrits pour un shell POSIX")

SOUS_COMMANDES = ("rendu", "demo", "plan", "prompt", "ia", "narrations", "voix", "ollama", "claude", "tts",
                  "illustrations", "images", "dessiner", "auto", "comfyui", "verifier-ia", "miniature",
                  "publication", "short")
# Nom anglais → nom français (les autres sous-commandes portent le même nom dans les deux langues).
SOUS_COMMANDES_EN = {"render": "rendu", "outline": "plan", "import": "ia", "voice": "voix", "draw": "dessiner",
                     "check-ai": "verifier-ia", "thumbnail": "miniature", "publish": "publication"}
# Forme anglaise → forme française : le code ne voit que la française (nom de l'option, valeur d'un choix).
OPTIONS_EN = {"--output": "--sortie", "--duration": "--duree", "--preview": "--apercu",
              "--no-extras": "--sans-annexes", "--thumbnail": "--miniature", "--tone": "--ton", "--model": "--modele",
              "--all": "--toutes", "--engine": "--moteur", "--skip": "--sans", "--token": "--jeton",
              "--as-default": "--par-defaut", "--no-test": "--sans-essai", "--tool": "--outil",
              "--subtitles": "--sous-titres", "--dir": "--dossier", "--writer": "--redacteur",
              "--models": "--modeles", "--text": "--texte"}
# Options de chaque sous-commande dans l'ordre de l'aide : les formes de chaque option, la française d'abord
# (« | » sépare les options) ; `--lang` est partout et ne figure pas ici.
OPTIONS = {
    "rendu": "-o --sortie --output | --apercu --preview | --scenes | --sans-annexes --no-extras | "
             "--miniature --thumbnail",
    "demo": "",
    "plan": "-o --sortie --output",
    "prompt": "--duree --duration | --ton --tone | --short | -o --sortie --output",
    "ia": "-o --sortie --output | --base | --short",
    "narrations": "",
    "voix": "",
    "ollama": "-o --sortie --output | --duree --duration | --ton --tone | --short | --modele --model",
    "claude": "-o --sortie --output | --duree --duration | --ton --tone | --short | --modele --model",
    "tts": "--toutes --all",
    "illustrations": "-o --sortie --output | --scenes",
    "images": "",
    "dessiner": "--scenes | --toutes --all | --moteur --engine",
    "auto": "--duree --duration | --ton --tone | --short | --redacteur --writer | --moteur --engine | "
            "--sans --skip | -o --sortie --output",
    "comfyui": "--dossier --dir | --modeles --models | --jeton --token | --par-defaut --as-default",
    "verifier-ia": "--outil --tool | --sans-essai --no-test",
    "miniature": "-o --sortie --output | --scene | --texte --text",
    "publication": "-o --sortie --output",
    "short": "-o --sortie --output | --sous-titres --subtitles",
}


@pytest.fixture(autouse=True)
def reglages_isoles(tmp_path, monkeypatch):
    """Les réglages que lit main() sont un fichier vierge : rien de la machine de développement ne filtre."""
    monkeypatch.setattr(config, "FICHIER_CONFIG", tmp_path / "config.json")


def _aide(capsys, arguments: list[str]) -> str:
    """Aide affichée par main(arguments), sur une ligne."""
    with pytest.raises(SystemExit) as arret:
        main(arguments)
    assert arret.value.code == 0
    return _une_ligne(capsys.readouterr().out)


def _fichiers(racine: Path) -> dict[str, object]:
    """Fichiers produits sous racine, comparables d'une syntaxe à l'autre : contenu des fichiers texte et des
    images, durée des vidéos (leur encodage n'a pas à être identique à l'octet près). La configuration et le
    journal de ComfyUI en sont exclus : ils ne sont pas des produits de la commande."""
    return {f.relative_to(racine).as_posix():
            round(duree_audio(str(f)), 1) if f.suffix == ".mp4" else hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(racine.rglob("*")) if f.is_file() and f.name not in ("config.json", "comfyui.log")}


def _verifier_paire(dossier: Path, preparer, anglais: list[str], francais: list[str], produits=()) -> dict:
    """Chaque syntaxe tourne dans un sous-dossier neuf de `dossier` que `preparer` remplit (« {} » reçoit son
    chemin) : même code de sortie (0), mêmes fichiers produits — dont ceux de `produits`. Renvoie ces fichiers."""
    resultats = []
    for nom, arguments in (("en", anglais), ("fr", francais)):
        racine = dossier / nom
        racine.mkdir(parents=True)
        preparer(racine)
        resultats.append((main([a.format(racine) for a in arguments]), _fichiers(racine)))
    assert resultats[0] == resultats[1], " ".join(anglais)
    code, fichiers = resultats[0]
    assert code == 0 and set(produits) <= set(fichiers), " ".join(anglais)
    return fichiers


def _projet(n: int = 2):
    """Projet léger (320 × 180, 12 images/s) de n scènes narrées : le rendu est rapide."""
    def preparer(racine: Path) -> None:
        scenes = [Scene(modele="titre", titre="Le thé", texte="Une histoire", narration="Voici l'histoire du thé."),
                  Scene(modele="libre", titre="Les origines", texte="En Chine", narration="Tout commence en Chine.")]
        Projet(largeur=320, hauteur=180, fps=12, scenes=scenes[:n]).enregistrer(racine / "the.json")
    return preparer


def _texte(nom: str, contenu: str):
    def preparer(racine: Path) -> None:
        (racine / nom).write_text(contenu, encoding="utf-8")
    return preparer


# --- Structure : la table des alias, telle que la CLI la déclare ------------------------------------
class _Arret(Exception):
    """Lève par l'analyse interceptée : main() s'arrête avant tout travail."""
    def __init__(self, parseur: argparse.ArgumentParser):
        self.parseur = parseur


def _options(nom: str) -> list[tuple[str, ...]]:
    return [tuple(o.split()) for o in OPTIONS[nom].split("|") if o.strip()]


def test_table_des_alias():
    """Chaque sous-commande anglaise mène à l'analyseur de sa jumelle française et args.commande garde le nom
    français ; chaque option anglaise est une forme de plus de l'option française (même dest : le code de la CLI
    ne change pas), affichée après elle ; la CLI déclare exactement la table ci-dessus."""
    def lever(parseur, *_):
        raise _Arret(parseur)
    with mock.patch.object(argparse.ArgumentParser, "parse_args", autospec=True, side_effect=lever):
        with pytest.raises(_Arret) as arret:
            main(["--help"])
    sous = next(a for a in arret.value.parseur._actions if isinstance(a, argparse._SubParsersAction))
    noms = sous._name_parser_map
    assert set(noms) == set(SOUS_COMMANDES) | set(SOUS_COMMANDES_EN)
    for en, fr in SOUS_COMMANDES_EN.items():
        assert noms[en] is noms[fr] and noms[fr].get_default("commande") == fr, en
    for fr in SOUS_COMMANDES:
        assert noms[fr].get_default("commande") == fr, fr        # alias ou nom : toujours le nom français
        actions = [a for a in noms[fr]._actions if a.option_strings and a.dest not in ("help", "lang")]
        assert [tuple(a.option_strings) for a in actions] == _options(fr), fr
        for a in actions:
            premiere = next(o for o in a.option_strings if o.startswith("--"))
            assert a.dest == premiere[2:].replace("-", "_"), (fr, a.option_strings)   # la française d'abord
    declarees = {o for fr in SOUS_COMMANDES for o in OPTIONS[fr].replace("|", " ").split()}
    assert set(OPTIONS_EN) <= declarees and set(OPTIONS_EN.values()) <= declarees
    action = next(a for a in noms["comfyui"]._actions if a.dest == "action")
    assert list(action.choices) == ["installer", "verifier", "essai", "install", "check", "try"]
    outil = next(a for a in noms["verifier-ia"]._actions if a.dest == "outil")
    assert list(outil.choices) == ["claude", "codex", "tous", "all"] and outil.default == "tous"


def test_aide_affiche_les_deux_noms(capsys):
    """Sans rien ajouter aux textes d'aide : la liste des sous-commandes montre « rendu (render) », l'aide de chaque
    sous-commande ses deux formes d'options — dans chaque langue, les noms ne se traduisant pas."""
    for code in ("en", "fr", "es"):
        sortie = _aide(capsys, ["--lang", code, "--help"])
        for en, fr in SOUS_COMMANDES_EN.items():
            assert f"{fr} ({en})" in sortie, (code, en)
    for fr in SOUS_COMMANDES:
        tokens = set(re.split(r"[ ,\[\]]+", _aide(capsys, [fr, "--lang", "en", "--help"])))
        assert "--lang" in tokens and set(OPTIONS[fr].replace("|", " ").split()) <= tokens, fr
    generale = _aide(capsys, ["--help"])
    for en in (*SOUS_COMMANDES_EN, *SOUS_COMMANDES):
        assert re.search(rf"(?<![\w-]){en}(?![\w-])", generale), en


# --- Comportement : la syntaxe anglaise fait le travail de la française ------------------------------
@pytest.mark.parametrize("anglais, francais, preparer, produits", [
    pytest.param(["render", "{}/the.json", "--preview", "--scenes", "1"],
                 ["rendu", "{}/the.json", "--apercu", "--scenes", "1"], _projet(), ("the_apercu.mp4",),
                 id="render --preview --scenes"),
    pytest.param(["render", "{}/the.json", "--output", "{}/video.mp4", "--scenes", "1"],
                 ["rendu", "{}/the.json", "--sortie", "{}/video.mp4", "--scenes", "1"], _projet(), ("video.mp4",),
                 id="render --output"),
    pytest.param(["render", "{}/the.json", "--thumbnail"], ["rendu", "{}/the.json", "--miniature"], _projet(1),
                 ("the.mp4", "the_miniature.png"), id="render --thumbnail"),
    pytest.param(["render", "{}/the.json", "--no-extras"], ["rendu", "{}/the.json", "--sans-annexes"], _projet(1),
                 ("the.mp4",), id="render --no-extras"),
    pytest.param(["import", "{}/reponse.txt", "-o", "{}/projet.json"],
                 ["ia", "{}/reponse.txt", "-o", "{}/projet.json"],
                 _texte("reponse.txt", REPONSE_IA), ("projet.json",), id="import"),
    pytest.param(["outline", "{}/plan.txt", "-o", "{}/projet.json"], ["plan", "{}/plan.txt", "-o", "{}/projet.json"],
                 _texte("plan.txt", "# Titre\nTexte.\n\n# Suite\nLigne 1\nLigne 2"), ("projet.json",), id="outline"),
    pytest.param(["publish", "{}/the.json", "-o", "{}/fiche.txt"], ["publication", "{}/the.json", "-o", "{}/fiche.txt"],
                 _projet(1), ("fiche.txt",), id="publish"),
])
def test_paires(tmp_path, anglais, francais, preparer, produits):
    fichiers = _verifier_paire(tmp_path, preparer, anglais, francais, produits)
    annexes = [f for f in fichiers if f.endswith(".srt") or f.endswith(".txt")]
    if anglais[0] == "render" and "--scenes" not in anglais:      # rendu complet de la scène unique
        assert bool(annexes) == ("--no-extras" not in anglais), anglais   # .srt et fiche de publication, sauf --no-extras


def test_prompt(tmp_path, monkeypatch):
    """--duration et --tone arrivent à construire_prompt comme --duree et --ton."""
    vus = []
    construire = ia.construire_prompt

    def espion(texte, duree, ton, *args, **kwargs):
        vus.append((duree, ton))
        return construire(texte, duree, ton, *args, **kwargs)
    monkeypatch.setattr(ia, "construire_prompt", espion)
    _verifier_paire(tmp_path, _texte("texte.txt", "Le thé est né en Chine.\nIl a conquis le monde entier."),
                    ["prompt", "{}/texte.txt", "--duration", "2", "--tone", "curieux", "-o", "{}/prompt.txt"],
                    ["prompt", "{}/texte.txt", "--duree", "2", "--ton", "curieux", "-o", "{}/prompt.txt"],
                    ("prompt.txt",))
    assert vus == [(2.0, "curieux")] * 2


def test_short(tmp_path):
    fichiers = _verifier_paire(tmp_path, _projet(),
                               ["short", "{}/the.json", "--subtitles", "simple", "-o", "{}/court.json"],
                               ["short", "{}/the.json", "--sous-titres", "simple", "-o", "{}/court.json"],
                               ("court.json",))
    for nom in ("en", "fr"):                                   # « simple », et non le karaoké par défaut
        assert json.loads((tmp_path / nom / "court.json").read_text(encoding="utf-8"))["sous_titres"] == "simple"


def test_thumbnail(tmp_path, monkeypatch):
    """--text et --scene choisissent le texte et la scène de la miniature, comme --texte et --scene."""
    vus = []
    exporter = P.exporter_miniature

    def espion(projet, scene, chemin, texte=""):
        vus.append((projet.scenes.index(scene), texte))
        return exporter(projet, scene, chemin, texte)
    monkeypatch.setattr(P, "exporter_miniature", espion)
    _verifier_paire(tmp_path, _projet(),
                    ["thumbnail", "{}/the.json", "--text", "3 errors", "--scene", "2"],
                    ["miniature", "{}/the.json", "--texte", "3 errors", "--scene", "2"], ("the_miniature.png",))
    assert vus == [(1, "3 errors")] * 2


def test_tts(tmp_path, monkeypatch):
    """--all régénère aussi les voix off à jour, comme --toutes ; sans l'option, seules les manquantes le sont."""
    demandes = []

    def generer(phrases, r, evenement=None, arret=None, persistant=None, projet=None):
        demandes.append([p.cle for p in phrases])
        for p in phrases:
            Path(p.sortie).write_bytes(b"RIFF voix off")
        return [{"cle": p.cle, "fichier": p.sortie, "etat": "fait", "duree": 2.0} for p in phrases]
    monkeypatch.setattr(tts, "generer", generer)

    def preparer(racine: Path) -> None:
        p = Projet(scenes=[Scene(modele="titre", titre="Le thé", narration="Voici l'histoire du thé."),
                           Scene(modele="libre", titre="Les origines", narration="Tout commence en Chine.")])
        (racine / "the_voix").mkdir()
        (racine / "the_voix" / "01.wav").write_bytes(b"RIFF ancienne")
        p.scenes[0].audio, p.scenes[0].audio_empreinte = str(racine / "the_voix" / "01.wav"), \
            tts.empreinte(p.scenes[0].narration, Reglages.charger())       # scène 1 à jour
        p.enregistrer(racine / "the.json")
    Reglages().enregistrer()
    resultats = []
    for nom, drap in (("en", "--all"), ("fr", "--toutes")):
        (tmp_path / nom).mkdir()
        preparer(tmp_path / nom)
        assert main(["tts", str(tmp_path / nom / "the.json")]) == 0   # sans l'option : la scène à jour est épargnée
        assert demandes[-1] == [1]
        resultats.append((main(["tts", str(tmp_path / nom / "the.json"), drap]), demandes[-1],
                          _fichiers(tmp_path / nom)))
    assert resultats[0] == resultats[1] and resultats[0][:2] == (0, [0, 1])


@posix
def test_draw_all(faux_codex, tmp_path):
    """--all redessine les scènes déjà illustrées, comme --toutes ; sans l'option, rien n'est refait."""
    faux_codex[0].enregistrer()
    resultats = []
    for cmd, drap in (("draw", "--all"), ("dessiner", "--toutes")):
        (tmp_path / cmd).mkdir()
        chemin = _projet_codex(tmp_path / cmd)
        assert main([cmd, str(chemin)]) == 0                        # premières illustrations
        faux_codex[1].unlink()
        assert main([cmd, str(chemin), drap]) == 0                  # tout est redessiné
        appels = len(faux_codex[1].read_text(encoding="utf-8").splitlines())
        resultats.append((appels, _fichiers(tmp_path / cmd)))
        faux_codex[1].unlink()
        assert main([cmd, str(chemin)]) == 0 and not faux_codex[1].exists()
    assert resultats[0] == resultats[1] and resultats[0][0] == 2


def _args_claude(trace: Path) -> list[str]:
    """Arguments de la dernière invocation du faux « claude » : `--version` seul, ou la question de test."""
    return json.loads(trace.read_text(encoding="utf-8"))["args"]


@posix
def test_check_ai(faux_codex, capsys):
    """--tool (all → tous) et --no-test : mêmes lignes que --outil et --sans-essai ; sans --no-test, la question de
    test part à Claude."""
    faux_codex[0].enregistrer()
    assert main(["check-ai", "--tool", "all", "--no-test"]) == 0
    anglais = capsys.readouterr().out
    assert len(anglais.splitlines()) == 2 and "connect" not in anglais.lower()
    assert _args_claude(faux_codex[1]) == ["--version"]           # la version seulement : pas de question de test
    assert main(["verifier-ia", "--outil", "tous", "--sans-essai"]) == 0
    assert capsys.readouterr().out == anglais and _args_claude(faux_codex[1]) == ["--version"]
    assert main(["check-ai", "--tool", "codex"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 1
    assert main(["verifier-ia", "--outil", "claude"]) == 0
    attendu = capsys.readouterr().out
    assert "connect" in attendu.lower() and _args_claude(faux_codex[1])[:1] == ["-p"]   # la question de test est partie
    assert main(["check-ai", "--tool", "claude"]) == 0 and capsys.readouterr().out == attendu


def _comfyui_installe(reglages: Reglages):
    """Installation ComfyUI factice, tous les fichiers de Z-Image Turbo en place, et réglages enregistrés."""
    def preparer(racine: Path) -> None:
        racine_comfy = _faux_comfyui(racine / "ComfyUI_windows_portable")
        modeles = C.installation(racine_comfy).modeles
        for f in C.MODELES["z-image-turbo"].fichiers:
            (modeles / f.dossier).mkdir(parents=True, exist_ok=True)
            (modeles / f.dossier / f.nom).write_bytes(b"")
        reglages.comfyui_dossier = str(racine_comfy)
        reglages.enregistrer()
    return preparer


def test_comfyui_moteur(faux_comfyui, tmp_path):
    """--engine comfyui dessine par ComfyUI, comme --moteur comfyui."""
    _reglages_comfyui(faux_comfyui).enregistrer()
    _verifier_paire(tmp_path, lambda racine: _projet_comfyui().enregistrer(racine / "the.json"),
                    ["draw", "{}/the.json", "--engine", "comfyui"], ["dessiner", "{}/the.json", "--moteur", "comfyui"],
                    ("the_illustrations/illus_01.png", "the_illustrations/illus_02.png"))


def test_comfyui_check(faux_comfyui, tmp_path, capsys):
    """check fait le travail de verifier."""
    preparer = _comfyui_installe(_reglages_comfyui(faux_comfyui))
    sorties = []
    for nom, action in (("en", "check"), ("fr", "verifier")):
        (tmp_path / nom).mkdir()
        preparer(tmp_path / nom)
        sorties.append((main(["comfyui", action]), capsys.readouterr().out.replace(str(tmp_path / nom), "")))
    assert sorties[0] == sorties[1] and sorties[0][0] == 0 and "complet" in sorties[0][1]


def test_comfyui_install(faux_comfyui, tmp_path, monkeypatch):
    """install --dir --models --token --as-default fait le travail de installer --dossier --modeles --jeton
    --par-defaut : modèle téléchargé, dossier retenu, ComfyUI moteur par défaut."""
    f = C.Fichier("vae", "ae.safetensors", faux_comfyui.url + "/fichier", 0.0)
    monkeypatch.setitem(C.MODELES, "z-image-turbo", C.Modele("z-image-turbo", "Z-Image Turbo", "image", (f,)))
    etats = []
    for nom, action, dossier, modeles, jeton, defaut in (
            ("en", "install", "--dir", "--models", "--token", "--as-default"),
            ("fr", "installer", "--dossier", "--modeles", "--jeton", "--par-defaut")):
        racine = tmp_path / nom
        racine.mkdir()
        _faux_comfyui(racine / "ComfyUI_windows_portable")
        Reglages().enregistrer()                                  # réglages vierges : le moteur par défaut est ChatGPT
        code = main(["comfyui", action, dossier, str(racine / "ComfyUI_windows_portable"), modeles, "z-image-turbo",
                     jeton, "hf_x", defaut])
        relu = Reglages.charger()
        etats.append((code, Path(relu.comfyui_dossier).relative_to(racine).as_posix(), relu.moteur_images,
                      (racine / "ComfyUI_windows_portable" / "ComfyUI" / "models" / "vae" / "ae.safetensors")
                      .read_bytes() == faux_comfyui.fichier))
    assert etats[0] == etats[1] == (0, "ComfyUI_windows_portable", "comfyui", True)


def test_comfyui_essai(faux_comfyui, tmp_path, monkeypatch):
    """try fait le travail de essai : une image d'essai, même code de sortie."""
    preparer = _comfyui_installe(_reglages_comfyui(faux_comfyui))
    etats = []
    for nom, action in (("en", "try"), ("fr", "essai")):
        racine = tmp_path / nom
        racine.mkdir()
        preparer(racine)
        monkeypatch.setattr(C, "JOURNAL", racine / "comfyui.log")   # l'image d'essai va à côté du journal
        etats.append((main(["comfyui", action]), _fichiers(racine)))
    assert etats[0] == etats[1] and etats[0][0] == 0
    assert any(f.startswith("essai_comfyui/") and f.endswith(".png") for f in etats[0][1])


def test_auto(faux_comfyui, tmp_path, monkeypatch):
    """--writer ollama et --skip illustrations : le scénario vient d'Ollama, aucune illustration n'est dessinée,
    la vidéo et la miniature sont produites — comme avec --redacteur et --sans."""
    redactions = []

    def generer(prompt, *args, **kwargs):
        redactions.append(prompt)
        return json.dumps(SCENARIO)
    monkeypatch.setattr(ollama, "generer", generer)
    monkeypatch.setattr(forfait, "generer_claude", lambda *a, **k: pytest.fail("le rédacteur doit être Ollama"))
    _reglages_comfyui(faux_comfyui).enregistrer()
    fichiers = _verifier_paire(tmp_path, _texte("texte.txt", "Le thé est né en Chine."),
                               ["auto", "{}/texte.txt", "--writer", "ollama", "--skip", "illustrations",
                                "-o", "{}/auto.json"],
                               ["auto", "{}/texte.txt", "--redacteur", "ollama", "--sans", "illustrations",
                                "-o", "{}/auto.json"], ("auto.json", "auto.mp4", "auto_miniature.png"))
    assert len(redactions) == 2 and not any(f.startswith("auto_illustrations") for f in fichiers)
