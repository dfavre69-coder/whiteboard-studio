"""Consolidation M3 (tâche 7b-2) : la langue du projet là où elle manquait (pilote automatique, TTS de la ligne de
commande, prompts ComfyUI), la langue de l'interface pour la progression et les erreurs du rendu, le oui/non de
l'installateur par langue, et les retours de revue (conseil « ComfyUI trop ancien », unités, langue du script TTS)."""
import builtins
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from whiteboard import comfyui as C
from whiteboard import config, i18n, ia, modeles, tts
from whiteboard import illustrations as I
from whiteboard.cli import _langue_demandee, main
from whiteboard.config import Reglages
from whiteboard.projet import Projet, Scene
from whiteboard.rendu import exporter
from i18n_lint import CARACTERES_FRANCAIS_SEULS
from test_cli_langue import _aide, reglages_tmp  # noqa: F401  (reglages_tmp : fixture importée)
from test_comfyui import SCENARIO, _projet, _reglages, faux  # noqa: F401  (faux : fixture importée)
from test_tts_langue import EMPREINTE_HERITEE
from test_whiteboard import _faux_qwen


def _faux_generer(vus: list):
    """tts.generer imité : note la langue du projet reçu, écrit un fichier par phrase."""
    def generer(phrases, r, evenement=None, arret=None, persistant=None, projet=None):
        vus.append(getattr(projet, "langue", None))
        for p in phrases:
            Path(p.sortie).parent.mkdir(parents=True, exist_ok=True)
            Path(p.sortie).write_bytes(b"RIFF voix off")
        return [{"cle": p.cle, "fichier": p.sortie, "etat": "fait", "duree": 2.0} for p in phrases]
    return generer


# --- E.1 : libellé du moteur sur la ligne du pilote automatique -------------------------------
def test_pilote_automatique_moteur_traduit(faux, tmp_path, monkeypatch):
    from whiteboard import automatique, forfait
    monkeypatch.setattr(forfait, "generer_claude", lambda *a, **k: json.dumps(SCENARIO))
    affiches = []
    for code, moteur, ligne in (
            ("fr", "ComfyUI (local, sur la carte graphique)",
             "2. Illustrations (ComfyUI (local, sur la carte graphique))…\n"),                 # texte d'origine, octet pour octet
            ("es", "ComfyUI (local, en la tarjeta gráfica)",
             i18n.tr("2. Illustrations ({engine})…\n", "es", engine="ComfyUI (local, en la tarjeta gráfica)"))):
        i18n.definir_langue(code)
        bilan = automatique.tout_faire("Un texte sur le thé.", _reglages(faux), short=True, racine=tmp_path,
                                       etapes=("illustrations",), afficher=affiches.append)
        assert bilan.ok
        assert ligne in affiches                                           # le libellé du moteur, traduit
        assert f"({moteur})" in ligne
    assert not any("on the graphics card" in m for m in affiches)      # plus jamais la source anglaise brute


# --- E.2 : progression du rendu dans la langue de l'interface, contenu dans celle du projet ----------------
def test_rendu_progression_interface_fr_projet_en(tmp_path):
    p = Projet(scenes=[Scene(modele="titre", titre="The tea", narration="Here is the story of tea.")],
               langue="en", sous_titres="simple")
    libelles = []
    sortie = tmp_path / "the.mp4"
    exporter(p, str(sortie), lambda f, m: libelles.append(m), echelle=0.5, fichiers_annexes=True)
    assert "Préparation de la scène 1/1…" in libelles and libelles[-1] == "Terminé"
    assert "Finalisation de la vidéo…" in libelles
    assert not any(m.startswith(("Preparing scene", "Scene 1/1 — frame", "Done", "Finalizing")) for m in libelles)
    assert (tmp_path / "the.srt").read_text(encoding="utf-8").count("Here is the story of tea.") == 1   # contenu : projet
    fiche = (tmp_path / "the_publication.txt").read_text(encoding="utf-8")
    assert fiche.startswith("TITLE (choose, 60 characters max.)")
    assert not set(fiche) & set(CARACTERES_FRANCAIS_SEULS)
    assert sortie.is_file()


def test_rendu_sans_scene_erreur_dans_la_langue_de_l_interface(tmp_path):
    with pytest.raises(ValueError, match="Le projet ne contient aucune scène."):
        exporter(Projet(scenes=[], langue="en"), str(tmp_path / "vide.mp4"))
    i18n.definir_langue("es")
    with pytest.raises(ValueError, match="El proyecto no contiene ninguna escena."):
        exporter(Projet(scenes=[], langue="fr"), str(tmp_path / "vide.mp4"))


# --- A : la voix off suit la langue du projet (lignes de commande tts et auto) ----------------------
def test_cli_tts_passe_le_projet_a_la_voix(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FICHIER_CONFIG", tmp_path / "config.json")
    Reglages().enregistrer()                                   # tts_langue vide : langue du projet
    vus = []
    monkeypatch.setattr(tts, "generer", _faux_generer(vus))
    p = Projet(scenes=[Scene(modele="titre", titre="El té", narration="Aquí está la historia del té.")], langue="es")
    chemin = tmp_path / "te.json"
    p.enregistrer(chemin)
    assert main(["tts", str(chemin)]) == 0
    r = Reglages.charger()
    assert vus == ["es"]
    empreinte_es = tts.empreinte(p.scenes[0].narration, r, p)
    assert Projet.charger(chemin).scenes[0].audio_empreinte == empreinte_es
    assert empreinte_es != tts.empreinte(p.scenes[0].narration, r)      # sans projet : français, comme avant


def test_pilote_automatique_voix_et_prompt_du_projet(tmp_path, monkeypatch):
    from whiteboard import automatique, forfait
    reglages = Reglages()
    prompts, vus = [], []
    monkeypatch.setattr(forfait, "generer_claude",
                        lambda prompt, *a, **k: (prompts.append(prompt), json.dumps(SCENARIO))[1])
    monkeypatch.setattr(tts, "verifier_reglages", lambda r: None)
    monkeypatch.setattr(tts, "generer", _faux_generer(vus))
    bilan = automatique.tout_faire("Un texte sur le thé.", reglages, short=True, etapes=("voix",), racine=tmp_path,
                                   afficher=lambda m: None, base=Projet(langue="es"))
    p = Projet.charger(bilan.projet)
    assert p.langue == "es" and vus == ["es"]                       # projet de départ espagnol, interface française
    assert "Idioma del vídeo: español." in prompts[0] and "Langue de la vidéo" not in prompts[0]
    assert p.scenes[0].audio_empreinte == tts.empreinte(p.scenes[0].narration, reglages, p)
    assert p.scenes[0].audio_empreinte != tts.empreinte(p.scenes[0].narration, reglages)
    i18n.definir_langue("en")                                      # sans projet de départ : nouveau projet → langue de l'interface
    bilan = automatique.tout_faire("A text about tea.", reglages, short=True, etapes=(),
                                   sortie=tmp_path / "en.json", afficher=lambda m: None)
    assert "Video language: English." in prompts[1]
    assert Projet.charger(bilan.projet).langue == "en"


def test_prompts_comfyui_dans_la_langue_du_projet():
    p = Projet(scenes=[Scene(modele="titre", titre="The tea", texte="A story", narration="Here is the story of tea.")],
               langue="en")
    demandes = I.preparer(p, [0])
    plan = C.plan_prompts(p, demandes)                             # interface française, projet anglais
    assert plan.images[0][1] == "scène 1"                          # libellé affiché : langue de l'interface
    assert plan.images[0][2].startswith("Illustration of the following idea: The tea. A story. Here is the story of tea.")
    assert "Subject of the video: The tea" in plan.consigne and "Sujet de la vidéo" not in plan.consigne
    assert "Voice-over: Here is the story of tea." in plan.consigne
    i18n.definir_langue("en")                                      # interface anglaise, projet français
    p.langue = "fr"
    plan = C.plan_prompts(p, demandes)
    assert plan.images[0][1] == "scene 1"
    assert plan.images[0][2].startswith("Illustration de l'idée suivante : The tea. A story. Here is the story of tea.")
    assert "Sujet de la vidéo : The tea" in plan.consigne and "Titre : The tea" in plan.consigne


def test_prompts_chatgpt_dans_la_langue_du_projet(faux, tmp_path, monkeypatch):
    """Pilote automatique (moteur ChatGPT) et commandes « illustrations » / « dessiner » : les scènes décrites
    dans le prompt suivent la langue du projet ; le fichier-modèle, lui, reste le français."""
    from whiteboard import automatique, forfait
    monkeypatch.setattr(forfait, "generer_claude", lambda *a, **k: json.dumps(SCENARIO))

    def generer_illustrations(demandes, dossier, r, etat, arret=None):
        vus.extend(d.prompt for d in demandes)
        return [], []
    vus = []
    monkeypatch.setattr(forfait, "generer_illustrations", generer_illustrations)
    bilan = automatique.tout_faire("Un texte sur le thé.", _reglages(faux), moteur="chatgpt", short=True,
                                   etapes=("illustrations",), racine=tmp_path, afficher=lambda m: None,
                                   base=Projet(langue="en"))            # interface française, projet anglais
    assert len(vus) == 2 and all("Scene: " in t for t in vus)
    assert any("Scene: chapter title" in t for t in vus) and not any("Scène :" in t for t in vus)
    assert all("Sujet de la vidéo" in t for t in vus)                   # le fichier prompt_illustrations.md reste français
    chemin = tmp_path / "en.json"
    Projet.charger(bilan.projet).enregistrer(chemin)
    sortie = tmp_path / "prompts.txt"
    assert main(["illustrations", str(chemin), "-o", str(sortie)]) == 0
    texte = sortie.read_text(encoding="utf-8")
    assert "Scene: chapter title" in texte and "Scène :" not in texte and "Sujet de la vidéo" in texte
    del vus[:]
    assert main(["dessiner", str(chemin), "--moteur", "chatgpt"]) == 0
    assert len(vus) == 2 and not any("Scène :" in t for t in vus)
    i18n.definir_langue("en")                                           # interface anglaise, projet français
    p = _projet()
    p.enregistrer(chemin)
    assert main(["illustrations", str(chemin), "-o", str(sortie)]) == 0
    assert "Scène : titre de chapitre" in sortie.read_text(encoding="utf-8")


# --- A : cli.main() transmet --lang à l'interface, avec ou sans le paramètre de 7b-1 ------------------
def test_cli_transmet_la_langue_a_l_interface(tmp_path, monkeypatch):
    gui = pytest.importorskip("whiteboard.gui")
    appels = []
    monkeypatch.setattr(gui, "lancer", lambda chemin_projet=None, langue=None: appels.append((chemin_projet, langue)))
    assert main(["--lang", "es"]) == 0 and appels == [(None, "es")]
    assert main([]) == 0 and appels[-1] == (None, None)            # pas de --lang : l'interface résout ses réglages
    projet = tmp_path / "projet.json"
    assert main([str(projet)]) == 0 and appels[-1] == (str(projet), None)          # double-clic : pas de --lang, l'interface résout ses réglages
    assert main([str(projet), "--lang", "es"]) == 0 and appels[-1] == (str(projet), "es")    # projet donné : --lang est transmise aussi
    monkeypatch.setattr(gui, "lancer", lambda chemin_projet=None: appels.append((chemin_projet, "signature d'avant")))
    assert main(["--lang", "es"]) == 0 and appels[-1] == (None, "signature d'avant")       # fusion de 7b-1 pas encore là


# --- B / E.4 : oui et non de l'installateur par langue de l'interface ----------------------------------
def _repondre(monkeypatch, *reponses: str, posees: list | None = None):
    """input() donne `reponses` dans l'ordre, puis lève EOFError : une réponse méconnue (question reposée) rend le
    défaut au lieu de tourner sans fin."""
    restants = list(reponses)

    def input_(question=""):
        if posees is not None:
            posees.append(question)
        if not restants:
            raise EOFError
        return restants.pop(0)
    monkeypatch.setattr(builtins, "input", input_)


@pytest.mark.parametrize("code,suffixes,oui,non", [
    ("fr", ("[O/n]", "[o/N]"), ("o", "oui", "y", "yes", "OUI", "ou"), ("n", "no", "N", "non")),
    ("en", ("[Y/n]", "[y/N]"), ("y", "yes", "Y", "ye"), ("n", "no", "N")),
    ("es", ("[S/n]", "[s/N]"), ("s", "si", "sí", "y", "yes", "SÍ"), ("n", "no", "N")),
])
def test_oui_par_langue(monkeypatch, code, suffixes, oui, non):
    i18n.definir_langue(code)
    assert (i18n.tr("[Y/n]", code), i18n.tr("[y/N]", code)) == suffixes   # le suffixe affiché suit la langue
    posees = []
    for reponse in oui:                                   # défaut contraire : seul un « oui » reconnu rend True
        _repondre(monkeypatch, reponse, posees=posees)
        assert C._oui("Continuer ?", defaut=False) is True, (code, reponse)
    for reponse in non:                                   # défaut contraire : seul un « non » reconnu rend False
        _repondre(monkeypatch, reponse, posees=posees)
        assert C._oui("Continuer ?") is False, (code, reponse)
    assert posees and all(q == f"Continuer ? {suffixes[1]} " for q in posees[:len(oui)])
    assert all(q == f"Continuer ? {suffixes[0]} " for q in posees[len(oui):])


@pytest.mark.parametrize("code,oui_autre_langue,oui", [
    ("fr", "s", "o"), ("fr", "si", "oui"), ("en", "o", "y"), ("en", "s", "yes"), ("es", "o", "s"), ("es", "oui", "sí"),
])
def test_oui_repose_la_question_hors_sa_langue(monkeypatch, code, oui_autre_langue, oui):
    i18n.definir_langue(code)
    posees = []
    _repondre(monkeypatch, oui_autre_langue, oui, posees=posees)
    assert C._oui("Continuer ?", defaut=False) is True     # l'autre langue n'est pas un oui : la question est reposée
    assert len(posees) == 2
    _repondre(monkeypatch, oui_autre_langue, posees=posees)
    assert C._oui("Continuer ?", defaut=False) is False    # seul, il ne vaut pas « oui » (fin de saisie → défaut)


def test_oui_entree_et_eof_gardent_le_defaut(monkeypatch):
    for code in ("fr", "en", "es"):
        i18n.definir_langue(code)
        _repondre(monkeypatch, "", "  ")
        assert C._oui("Continuer ?") is True and C._oui("Continuer ?", defaut=False) is False
        _repondre(monkeypatch)
        assert C._oui("Continuer ?") is True and C._oui("Continuer ?", defaut=False) is False
        _repondre(monkeypatch, "x?", "peut-être")
        assert C._oui("Continuer ?", defaut=False) is False and C._oui("Continuer ?") is True   # reposée, puis défaut


# --- E.7 : le conseil « ComfyUI trop ancien » lit le texte brut de ComfyUI --------------------------
def _refus(message: str, details: str) -> str:
    return json.dumps({"error": {"message": "Prompt outputs failed validation"},
                       "node_errors": {"28": {"class_type": "UNETLoader", "errors": [
                           {"message": message, "details": details}]}}})


def test_conseil_comfyui_ancien_porte_sur_le_texte_brut():
    i18n.definir_langue("en")
    texte = C._erreur_workflow(_refus("File not found", "ckpt 'x' not found"))
    assert "node 28 (UNETLoader): File not found ckpt 'x' not found" in texte   # message traduit, à afficher…
    assert "too old" not in texte                                               # … mais pas de conseil hors de propos
    assert "may be too old" in C._erreur_workflow(_refus("Node not found", ""))
    i18n.definir_langue("fr")
    texte = C._erreur_workflow(_refus("Node not found", ""))
    assert "nœud 28 (UNETLoader) : Node not found" in texte and "peut-être trop ancien" in texte


# --- E.3 : unités et langue du script de travail TTS -------------------------------------------------
@pytest.mark.parametrize("code,go,mo", [("fr", "Go", "Mo"), ("en", "GB", "MB"), ("es", "GB", "MB")])
def test_taille_par_langue(code, go, mo):
    i18n.definir_langue(code)
    assert C._taille(2e9) == f"2.0 {go}" and C._taille(500e6) == f"500 {mo}"


def test_langue_interface_du_travail_fait_la_langue_des_messages_du_script(tmp_path, monkeypatch):
    r, _ = _faux_qwen(tmp_path, monkeypatch)
    i18n.definir_langue("es")
    travail = tts._travail([tts.Phrase("Una frase.", str(tmp_path / "v" / "01.wav"), 0)],
                           r, Projet(scenes=[Scene(narration="Una frase.")], langue="en"))
    assert travail["langue"] == "English" and travail["langue_interface"] == "es"   # voix : projet ; messages : interface
    fichier = tmp_path / "travail.json"
    fichier.write_text(json.dumps(travail), encoding="utf-8")
    res = subprocess.run([sys.executable, str(tts.SCRIPT_TRAVAIL), str(fichier)], capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    messages = " ".join(json.loads(l).get("message", "") for l in res.stdout.splitlines() if l.startswith("{"))
    assert "Cargando el modelo" in messages and "Modelo cargado" in messages
    assert "Chargement du modèle" not in messages and "Loading the model" not in messages


def test_salut_du_serveur_tts_dans_la_langue_du_premier_travail(tmp_path, monkeypatch):
    r, _ = _faux_qwen(tmp_path, monkeypatch)
    travaux = []
    for code in ("es", "en"):
        i18n.definir_langue(code)
        travaux.append(tts._travail([tts.Phrase("Una frase.", str(tmp_path / code / "01.wav"), 0)], r,
                                    Projet(scenes=[Scene(narration="Una frase.")], langue="es")))
    entree = "".join(json.dumps(t) + "\n" for t in travaux) + json.dumps({"commande": "quitter"}) + "\n"
    res = subprocess.run([sys.executable, str(tts.SCRIPT_TRAVAIL), "--serveur"], input=entree, capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    saluts = [json.loads(l)["message"] for l in res.stdout.splitlines() if l.startswith("{") and '"serveur"' in l]
    assert saluts == ["Qwen3-TTS listo para recibir trabajos."]     # un seul salut, dans la langue du premier travail
    assert res.returncode == 0 and sum('"termine"' in l for l in res.stdout.splitlines()) == 2


# --- A : style et modèles d'illustration sont des sources anglaises traduites ------------------------
def test_style_et_modeles_illustration_traduits():
    assert I.style_par_defaut("fr").startswith("Illustration au style « vectoriel plat »")   # texte d'origine, octet pour octet
    assert I.style_par_defaut("fr") == i18n.catalogue("fr")[I.STYLE_PAR_DEFAUT]
    assert I.STYLE_PAR_DEFAUT == I.style_par_defaut("en") and I.style_par_defaut("es") != I.STYLE_PAR_DEFAUT
    assert {k: i18n.tr(v, "fr") for k, v in I.LIBELLES_MODELES.items()} == {
        "libre": "image et texte", "titre": "titre de chapitre", "liste": "liste à puces", "chiffre": "chiffre clé"}
    assert I.LIBELLES_MODELES_PROMPT is I.LIBELLES_MODELES
    for code in ("en", "es"):   # anglais : aucun caractère non anglais ; espagnol : aucune lettre du français seul
        textes = I.style_par_defaut(code) + "".join(i18n.tr(v, code) for v in I.LIBELLES_MODELES.values())
        assert not set(textes) & set(CARACTERES_FRANCAIS_SEULS if code == "en" else "àâçèêëîïôùûœ"), code
    assert [i18n.tr(I.LIBELLES_MODELES[k], "es") for k in I.LIBELLES_MODELES] == [
        "imagen y texto", "título de capítulo", "lista con viñetas", "cifra clave"]


# --- Revue M3 : proportion (« de », « en », « of » sont des mots ordinaires) ----------------------------
@pytest.mark.parametrize("titre,attendu", [
    ("Étape 3 de 2024", None),         # une date : pas une proportion, le chemin par défaut s'applique
    ("5 de 2", None), ("2024 en 3", None), ("50 of 1000", None),
    ("3 of 10", (3, 10)), ("3 de cada 10", (3, 10)), ("3 de 10", (3, 10)), ("3 en 10", (3, 10)),
    ("3 out of 10", (3, 10)), ("3 sur 10", (3, 10)), ("3/10", (3, 10)), ("1 sur 4", (1, 4)),
    ("5 sur 2", (5, 2)), ("5/2", (5, 2)),          # « sur » et « / » sont sans ambiguïté : inchangés
    ("3 personnes sur 10", (3, 10)), ("30 %", None),
])
def test_proportion_separateurs_ordinaires(titre, attendu):
    assert modeles.analyser_proportion(titre, "") == attendu


# --- Revue M3 : virgule décimale espagnole, cosmétique ---------------------------------------------------
def test_prompt_es_virgule_decimale():
    assert ia.SEPARATEUR_DECIMAL == {"fr": ",", "en": ".", "es": ","}
    prompt = ia.construire_prompt("Un texto.", 2.5, "", False, langue="es")
    assert "alrededor de 2,5 minuto(s)" in prompt and "2.5" not in prompt
    assert "about 2.5 minute(s)" in ia.construire_prompt("A text.", 2.5, "", False, langue="en")
    assert "environ 2,5 minute(s)" in ia.construire_prompt("Un texte.", 2.5, "", False, langue="fr")


def test_cosmetique_prompt_anglais_et_contenus_es():
    ressources = Path(ia.__file__).resolve().parent / "assets"
    en = (ressources / "prompt_video.en.md").read_text(encoding="utf-8")
    assert "“87%”" in en and "“ 87 % ”" not in en
    es = i18n.catalogue("es")
    assert es["nature and weather"] == "naturaleza y meteorología"
    assert any(v.endswith("Conservar la diversión") for v in es.values())
    assert not any(v.endswith("Conservar las ganas") for v in es.values())


# --- Revue finale : `--lang` répétée — la dernière valeur fait foi, comme pour argparse -------------------
def test_langue_demandee_est_la_derniere():
    """La langue est lue dans argv avant l'analyse (l'aide est rédigée dans cette langue) : elle doit être celle que
    retient argparse quand `--lang` est répétée — la dernière, détachée ou accolée."""
    assert [_langue_demandee(a) for a in (
            ["--lang", "fr", "--lang", "es", "--help"],
            ["rendu", "--lang=fr", "--lang", "es", "--help"],
            ["--lang", "es", "--lang=fr", "--help"],
            ["rendu", "--lang", "fr", "--lang", "es", "p.json"],
            ["--lang", "es"], ["--lang=es"], ["rendu", "--lang=es", "p.json"])] == ["es", "es", "fr", "es", "es", "es", "es"]
    assert _langue_demandee([]) is None and _langue_demandee(["rendu", "p.json"]) is None
    assert _langue_demandee(["rendu", "p.json", "--lang"]) is None       # écrit en dernier, sans valeur
    assert _langue_demandee(["--lang", "fr", "p.json", "--lang"]) == "fr"   # argparse refusera : « fr » reste lu


def test_cli_lang_repatee_aide_dans_la_derniere_langue(capsys, reglages_tmp):
    """`--lang fr … --lang es --help` : argparse retient « es » ; l'aide est en espagnol, comme si seul `--lang es`
    était écrit (auparavant : la première valeur, l'aide en français)."""
    cle = "interface language (default: the Settings language, else the system language)"
    for arguments in (["--lang", "fr", "--lang", "es", "--help"], ["rendu", "--lang=fr", "--lang", "es", "--help"]):
        sortie = _aide(capsys, arguments)
        assert i18n.langue_courante() == "es", arguments
        assert " ".join(i18n.tr(cle, "es").split()) in sortie and i18n.tr(cle, "fr") not in sortie, arguments
    assert i18n.langue_courante() == "es"


# --- Revue finale (G7) : l'empreinte d'une voix off d'avant l'i18n est inchangée ---------------------------
def _empreinte_d_avant(texte: str, r: Reglages) -> str:
    """tts.empreinte() de 23ad1ae (main, avant l'i18n), recopiée telle quelle : le réglage `tts_langue` entrait tel
    quel dans l'empreinte — « French », le défaut de tout config.json existant."""
    ref = Path(r.tts_voix_reference) if r.tts_voix_reference else None
    infos_ref = (str(ref), ref.stat().st_mtime, ref.stat().st_size) if ref and ref.exists() else None
    contenu = json.dumps([texte.strip(), r.tts_modele, "French", infos_ref, r.tts_texte_reference.strip(),
                          r.tts_locuteur, r.tts_consigne, r.tts_temperature], ensure_ascii=False)
    return hashlib.sha1(contenu.encode("utf-8")).hexdigest()[:16]


def test_empreinte_inchangee_pour_un_projet_francais(tmp_path):
    """Après l'i18n, la langue résolue entre dans l'empreinte à la place du réglage : pour un projet français — celui
    d'un fichier d'avant, sans clé « langue », ou d'un objet sans cet attribut — et le réglage « French » de tout
    config.json existant, elle est celle d'avant : les voix off déjà générées restent à jour, rien n'est regénéré.
    `_empreinte_d_avant` recopie la formule d'origine ; les valeurs attendues ont été calculées par la fonction de
    23ad1ae elle-même (lue avec `git show`), pas par la formule recopiée."""
    texte = Scene(narration="Le thé est une boisson millénaire.").narration
    reference = tmp_path / "voix.wav"
    reference.write_bytes(b"RIFF reference")
    custom = {"tts_modele": "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice", "tts_locuteur": "Serena",
              "tts_consigne": "Lis calmement."}
    base = {"tts_modele": "Qwen/Qwen3-TTS-12Hz-1.7B-Base", "tts_texte_reference": "Bonjour.",
            "tts_voix_reference": str(reference)}
    herite = Projet.depuis_dict({"scenes": [{"narration": texte}]})    # fichier d'avant l'i18n : pas de clé « langue »
    assert herite.langue == "fr"
    assert _empreinte_d_avant("x", Reglages(tts_langue="French")) == EMPREINTE_HERITEE   # la formule recopiée est bien celle d'avant
    for champs, attendu in (({}, "b37c7a4ec888cafc"), (custom, "ceb6baed03760eb1"),
                            (base, None)):                 # extrait réel : sa date et sa taille entrent dans l'empreinte
        r = Reglages(tts_langue="French", **champs)
        originale = _empreinte_d_avant(texte, r)
        assert attendu in (None, originale)
        sans_langue = SimpleNamespace(scenes=[Scene(narration=texte)])
        for projet in (herite, sans_langue, Projet(langue="fr", scenes=[Scene(narration=texte)]), None):
            assert tts.empreinte(texte, r, projet) == originale, (champs.keys(), projet)
        assert tts.empreinte(texte, r, Projet(langue="en")) == originale    # réglage explicite : il fait foi


def test_les_visuels_integres_ne_sont_pas_des_fichiers_manquants(tmp_path):
    """`clipart:…`, `icone:…`, `personne:…` sont des références de bibliothèque, pas des fichiers : le contrôle
    avant rendu ne doit pas les signaler comme introuvables (seuls les chemins absents comptent)."""
    from whiteboard import gui
    from whiteboard.projet import Projet, Scene
    existant = tmp_path / "image.png"
    existant.write_bytes(b"\x89PNG\r\n\x1a\n")
    p = Projet(scenes=[Scene(image="clipart:main-qui-ecrit"), Scene(image="icone:language"),
                       Scene(image="personne:femme,pensive,lunettes"), Scene(image=str(existant)),
                       Scene(image=str(tmp_path / "absente.png")), Scene(image="")])
    assert gui.fichiers_manquants(p) == [str(tmp_path / "absente.png")]
