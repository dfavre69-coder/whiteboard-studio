"""CLI : réglage « langue », option --lang, aide et messages traduits."""
import json
import re
from dataclasses import fields

import pytest

from i18n_lint import CARACTERES_FRANCAIS_SEULS
from whiteboard import config, forfait, i18n, ia
from whiteboard.cli import main
from whiteboard.config import Reglages
from whiteboard.projet import Projet, Scene

SOUS_COMMANDES = ("rendu", "demo", "plan", "prompt", "ia", "narrations", "voix", "ollama", "claude", "tts",
                  "illustrations", "images", "dessiner", "auto", "comfyui", "verifier-ia", "miniature",
                  "publication", "short")
DESCRIPTION = "“Hand that draws” videos."
AIDE_LANG = "interface language (default: the Settings language, else the system language)"
# Clés anglaises des textes d'aide de chaque sous-commande : la sienne d'abord (elle figure dans l'aide générale),
# puis celles de ses options (elles figurent dans sa propre aide).
AIDES = {
    "rendu": ("render a project's video", "MP4 file (default: next to the project)", "quick low-definition render",
              "numbers of the scenes to render, e.g. 1,3", "do not write the .srt or the publication sheet",
              "also write the thumbnail (PNG) next to the video"),
    "demo": ("create the demonstration project",),
    "plan": ("create a project from a text outline (# Title / text)", "JSON project to create"),
    "prompt": ("prepare the “text → video” prompt for an AI", "source text file",
               "target length in minutes (default 3)", "target audience and tone",
               "YouTube Short: vertical, under a minute", "file where the prompt is written (otherwise: displayed)"),
    "ia": ("create a project from an AI's answer", "file containing the AI's answer", "JSON project to create",
           "project whose settings are reused (format, hand, music…)", "Short format (1080 × 1920, fast pacing)"),
    "narrations": ("export the voice-over texts (01.txt, 02.txt…)",),
    "voix": ("attach a folder's audio files to the scenes",),
    "ollama": ("have the project written by a local Ollama model", "source text file", "JSON project to create",
               "Ollama model (otherwise: the one from the Settings)"),
    "claude": ("have the project written by Claude (subscription, through Claude Code)", "source text file",
               "JSON project to create", "Claude model: sonnet, opus… (otherwise: the one from the Settings)"),
    "tts": ("generate the voice-overs of the narrations with Qwen3-TTS", "also regenerate the up-to-date voice-overs"),
    "illustrations": ("prepare the image prompts (batches of 10) for ChatGPT",
                      "text file of the prompts (otherwise: displayed)",
                      "numbers of the scenes (default: “image and text” scenes and titles)"),
    "images": ("attach the images of one or more zip files to the scenes", "zip or images"),
    "dessiner": ("have the illustrations drawn by ChatGPT (Codex, subscription)",
                 "numbers of the scenes (default: “image and text” scenes and titles)",
                 "also redraw the scenes already illustrated", "default: the one from the Settings"),
    "auto": ("fully automatic: script, illustrations, voice-over and video", "source text file",
             "who writes the script", "illustrations (default: the one from the Settings)",
             "steps to skip, e.g. illustrations,video",
             "JSON project to create (default: Documents\\Whiteboard Studio\\date-title)"),
    "comfyui": ("install or check ComfyUI (local illustrations)",
                "installer: an existing ComfyUI, or the folder where it will be installed",
                "installer: comma-separated list (z-image-turbo,flux2-klein-4b,ltx-2.5); without this option, "
                "the questions are asked", "Hugging Face token (restricted-access models, e.g. LTX-2.5)",
                "installer: ComfyUI becomes the default engine"),
    "verifier-ia": ("check Claude Code and Codex (installed, logged in)", "Claude: do not send a test question"),
    "miniature": ("make a project's YouTube thumbnail (PNG)", "PNG file (default: project-name_thumbnail.png)",
                  "number of the scene to use (default: the most telling one)",
                  "thumbnail text (default: the AI's, otherwise the title)"),
    "publication": ("display the publication sheet (titles, description, hashtags…)",
                    "text file (otherwise: displayed)"),
    "short": ("turn a project into a Short: vertical, brisk pacing, subtitles",
             "JSON project to create (default: project-name_short.json)"),
}


@pytest.fixture
def reglages_tmp(tmp_path, monkeypatch):
    """Réglages dans un fichier temporaire et système « de langue anglaise » : la langue ne dépend que du test."""
    monkeypatch.setattr(config, "FICHIER_CONFIG", tmp_path / "config.json")
    monkeypatch.setenv("LC_ALL", "C")
    monkeypatch.delenv("LC_MESSAGES", raising=False)
    monkeypatch.delenv("LANG", raising=False)
    return tmp_path / "config.json"


def _une_ligne(texte: str) -> str:
    """Réunit une aide sur une ligne : fins de ligne d'argparse (y compris après un tiret) et espaces réunis."""
    return " ".join(re.sub(r"- *\n *", "-", texte).split())


def _aide(capsys, arguments: list[str]) -> str:
    """Aide affichée par main(arguments) — qui doit terminer par SystemExit(0) —, sur une seule ligne."""
    with pytest.raises(SystemExit) as arret:
        main(arguments)
    captured = capsys.readouterr()
    assert arret.value.code == 0, captured.err
    return _une_ligne(captured.out)


def _sous_commandes(capsys) -> tuple[str, ...]:
    """Sous-commandes déclarées par la CLI, lues dans son aide ({rendu,demo,…}) : SOUS_COMMANDES doit les suivre."""
    groupes = re.findall(r"\{([^{}]*)\}", _aide(capsys, ["--help"]), re.S)   # la liste la plus longue : l'autre est {en,es,fr}
    return tuple(re.sub(r"\s+", "", max(groupes, key=len)).split(","))


def _absents(capsys, arguments: list[str], code: str, cles) -> list[str]:
    """Clés dont le texte en langue `code` — la clé elle-même en anglais, faute de catalogue — ne figure pas
    dans l'aide affichée par main(arguments)."""
    sortie = _aide(capsys, arguments)
    return [cle for cle in cles if i18n.tr(cle, code) not in sortie]


def test_reglages_langue_defaut_et_persiste(tmp_path):
    assert Reglages().langue == ""
    assert [f.name for f in fields(Reglages)][-1] == "langue"     # dernier champ : les appels positionnels ne bougent pas
    chemin = tmp_path / "c.json"
    r = Reglages()
    r.langue = "es"
    r.enregistrer(chemin)
    assert json.loads(chemin.read_text(encoding="utf-8"))["langue"] == "es"
    assert Reglages.charger(chemin).langue == "es"
    chemin.write_text(json.dumps({"ollama_url": "http://x", "inconnu": 1}), encoding="utf-8")   # ancien fichier
    relu = Reglages.charger(chemin)
    assert relu.langue == "" and relu.ollama_url == "http://x"
    assert Reglages.charger(chemin / "absent.json").langue == ""


@pytest.mark.parametrize("code", ("es", "fr"))
def test_cli_lang_aide(capsys, reglages_tmp, code):
    """`--lang <code>` après la sous-commande : l'aide générale et celle de chaque sous-commande sont traduites,
    celle de --lang comprise ; en espagnol, aucun caractère propre au français."""
    # Les alias anglais (tâche 16) s'ajoutent à la liste ; test_cli_alias vérifie l'ensemble exact.
    assert set(SOUS_COMMANDES) <= set(_sous_commandes(capsys)), "une sous-commande manque à SOUS_COMMANDES/AIDES"
    absents = _absents(capsys, ["--lang", code, "--help"], code,
                      (DESCRIPTION, *(AIDES[cmd][0] for cmd in SOUS_COMMANDES)))
    for cmd in SOUS_COMMANDES:
        sortie = _aide(capsys, [cmd, "--lang", code, "--help"])
        assert "--lang" in sortie and i18n.langue_courante() == code, cmd
        if code == "es":
            assert not set(CARACTERES_FRANCAIS_SEULS) & set(sortie), f"{cmd} : du français dans l'aide espagnole"
        absents += [f"{cmd} : {cle!r}" for cle in _absents(capsys, [cmd, "--lang", code, "--help"], code,
                                                              (AIDE_LANG, *AIDES[cmd][1:]))]
    assert not absents, f"aide non traduite en {code} :\n" + "\n".join(absents)


@pytest.mark.parametrize("option", (["--lang", "es"], ["--lang=es"]))
def test_cli_lang_avant_reglages(capsys, reglages_tmp, option):
    """`--lang es` (valeur détachée ou accolée) l'emporte sur les réglages (fr), et `--help` est déjà traduite."""
    Reglages(langue="fr").enregistrer(reglages_tmp)
    sortie = _aide(capsys, ["rendu", *option, "--help"])
    assert i18n.catalogue("es")["MP4 file (default: next to the project)"] in sortie
    assert i18n.catalogue("fr")["MP4 file (default: next to the project)"] not in sortie
    assert i18n.langue_courante() == "es"


def test_cli_langue_des_reglages_puis_du_systeme(capsys, reglages_tmp, monkeypatch):
    """Sans --lang : la langue des réglages ; réglage vide : celle du système — jamais celle laissée par un appel précédent."""
    Reglages(langue="fr").enregistrer(reglages_tmp)
    assert not _absents(capsys, ["--help"], "fr", (DESCRIPTION, "render a project's video"))
    for locale, code, cle in (("C", "en", "render a project's video"), ("es_ES.UTF-8", "es", "render a project's video")):
        monkeypatch.setenv("LC_ALL", locale)
        i18n.definir_langue("fr")                      # comme conftest avant chaque test : ne doit pas survivre
        Reglages(langue="").enregistrer(reglages_tmp)
        assert not _absents(capsys, ["--help"], code, (DESCRIPTION, cle)), locale
        assert i18n.langue_courante() == code


def test_cli_lang_invalide(capsys, reglages_tmp):
    with pytest.raises(SystemExit) as arret:
        main(["rendu", "--lang", "xx", "--help"])
    assert arret.value.code == 2
    assert "--lang" in capsys.readouterr().err


def test_cli_lang_appliquee(tmp_path, capsys, monkeypatch):
    """`--lang es` est appliquée avant le travail : le module appelé voit la langue espagnole, le message aussi."""
    txt, out = tmp_path / "texte.txt", tmp_path / "prompt.txt"
    txt.write_text("Le thé est né en Chine.\nIl a conquis le monde entier.", encoding="utf-8")
    vues = []
    construire = ia.construire_prompt

    def espion(texte, *args, **kwargs):
        vues.append(i18n.langue_courante())
        return construire(texte, *args, **kwargs)

    monkeypatch.setattr(ia, "construire_prompt", espion)
    assert main(["prompt", str(txt), "--lang", "es", "-o", str(out)]) == 0
    assert vues == ["es"] and out.is_file()
    assert "Prompt escrito en" in capsys.readouterr().out and i18n.langue_courante() == "es"


def test_cli_messages_traduits(tmp_path, capsys, reglages_tmp):
    """Messages de fin : pluriels en tr_n (le français d'origine, sans « (s) »), espagnol et anglais avec --lang."""
    plan = tmp_path / "plan.txt"
    for n, attendus in ((2, ("2 scènes →", "2 escenas →", "2 scenes →")), (1, ("1 scène →", "1 escena →", "1 scene →"))):
        plan.write_text("# Titre\nTexte.\n" * n, encoding="utf-8")
        sortie = tmp_path / f"projet{n}.json"
        for code, attendu in zip(("fr", "es", "en"), attendus):
            assert main(["plan", str(plan), "-o", str(sortie), "--lang", code]) == 0
            assert f"{attendu} {sortie}" in capsys.readouterr().out, (n, code)
    chemin = tmp_path / "the.json"
    Projet(scenes=[Scene(modele="libre", titre=t, texte=x, image="") for x, t in
                   (("Une histoire", "Le thé"), ("En Chine", "Les origines"))]).enregistrer(chemin)
    prompts = tmp_path / "prompts.txt"
    for code, attendu in (("fr", "2 images, 1 lot →"), ("es", "2 imágenes, 1 lote →"), ("en", "2 images, 1 batch →")):
        assert main(["illustrations", str(chemin), "-o", str(prompts), "--lang", code]) == 0
        assert f"{attendu} {prompts}" in capsys.readouterr().out, code          # deux comptes, deux pluriels
    vide = tmp_path / "vide.json"
    Projet(scenes=[]).enregistrer(vide)
    assert main(["dessiner", str(vide), "--lang", "fr"]) == 0
    assert ("Aucune scène à illustrer (déjà faites ? utilisez --toutes ou --scenes 2,4,…)."
            in capsys.readouterr().out)
    assert main(["dessiner", str(vide), "--lang", "es"]) == 0
    assert ("Ninguna escena que ilustrar (¿ya están hechas? use --toutes o --scenes 2,4,…)."
            in capsys.readouterr().out)
    assert main(["miniature", str(vide), "--lang", "fr"]) == 1
    assert "Le projet ne contient aucune scène." in capsys.readouterr().out
    assert main(["miniature", str(vide), "--lang", "en"]) == 1
    assert "The project contains no scene." in capsys.readouterr().out


def test_cli_verifier_ia_absents(capsys, reglages_tmp, monkeypatch):
    """verifier-ia sans outil installé : deux lignes alignées, dans la langue demandée ; code 10."""
    monkeypatch.setattr(forfait, "trouver", lambda *a: None)
    for code, lignes in (("fr", ("[absent]   claude : non installé.", "[absent]   codex : non installé.")),
                         ("es", ("[ausente]  claude: no instalado.", "[ausente]  codex: no instalado.")),
                         ("en", ("[missing]  claude: not installed.", "[missing]  codex: not installed."))):
        assert main(["verifier-ia", "--lang", code]) == 10
        assert capsys.readouterr().out.splitlines() == list(lignes), code
