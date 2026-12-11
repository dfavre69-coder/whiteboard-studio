"""Prompts IA par langue : un fichier prompt_video.<langue>.md par langue (repli sur le fichier français),
{LANGUE} rempli, section Short, phrase de durée, ton par défaut et listes de visuels dans la langue demandée ;
modèles des prompts d'illustrations traduits (le fichier prompt_illustrations.md, lui, ne parle pas de langue)."""
import re
import shutil
from pathlib import Path

import pytest

from whiteboard import i18n, ia
from whiteboard import illustrations as I
from whiteboard.projet import Projet, Scene

ASSETS = Path(ia.__file__).resolve().parent / "assets"
CODES = ("fr", "en", "es")
AUTRE = {"fr": "en", "en": "es", "es": "en"}            # langue de l'interface pendant le test : jamais la langue visée
PLACEHOLDERS_TACHE = {"DUREE", "NB_SCENES", "TON", "LANGUE"}
LIGNE_LANGUE = {"fr": "Langue de la vidéo : {LANGUE}.", "en": "Video language: {LANGUE}.",
                "es": "Idioma del vídeo: {LANGUE}."}
PHRASE_SHORT = {"fr": "environ 45 secondes (Short vertical)", "en": "about 45 seconds (vertical Short)",
                "es": "alrededor de 45 segundos (Short vertical)"}
TITRE_SHORT = {"fr": "## Format Short (vidéo verticale, option activée)",
               "en": "## Short format (vertical video, option enabled)",
               "es": "## Formato Short (vídeo vertical, opción activada)"}
GROUPE_ICONES = {"fr": "- idées et réflexion : ", "en": "- ideas and thinking : ", "es": "- ideas y reflexión : "}
GROUPE_CLIPARTS = {"fr": "- personnes et métiers : ", "en": "- people and professions : ",
                   "es": "- personas y oficios : "}
LIVRAISON = {"fr": ("## Livraison", "« FAIT »."), "en": ("## Delivery", "“DONE”."), "es": ("## Entrega", "« HECHO ».")}
LETTRES_FR = set("àâçèêëîïôùûœ")              # lettres du français seul (l'espagnol utilise « » et é)
FRANCAIS_SEUL = LETTRES_FR | {"«", "»"}       # pour l'anglais
PHRASE_SLUGS_FR = ("Les noms des visuels (`clipart:…`, `icone:…`, `personne:…`) restent en français ; "
                   "seuls les titres, textes et narrations sont écrits dans la langue demandée.")


def _placeholders(texte: str) -> set[str]:
    return set(re.findall(r"\{([A-Z_]+)\}", texte))


def _fichier(code: str) -> Path:
    return ASSETS / ("prompt_video.md" if code == "fr" else f"prompt_video.{code}.md")


def _slugs(lignes: str) -> list[list[str]]:
    """Les noms eux-mêmes (à droite du « : ») de chaque ligne de liste."""
    return [ligne.split(" : ", 1)[1].split(", ") for ligne in lignes.splitlines()[:-1]]


@pytest.mark.parametrize("code", CODES)
def test_fichiers_prompt_existents_et_placeholders(code):
    texte = _fichier(code).read_text(encoding="utf-8")
    trouves = _placeholders(texte)
    assert PLACEHOLDERS_TACHE <= trouves                                          # ceux de la tâche 14…
    assert trouves == _placeholders(_fichier("fr").read_text(encoding="utf-8"))   # …et exactement ceux du fichier français
    assert "- " + LIGNE_LANGUE[code] in texte and "clipart:" in texte
    assert ia.ANCRES_CLIPARTS[code] in texte and ia.PHRASES_DUREE[code] in texte
    assert "icone:…" in texte and "personne:…" in texte                          # la phrase sur les slugs, traduite
    if code != "fr":
        # « âgé » est un mot-clé de personnage (identifiant), il reste en français dans tous les fichiers
        lettres = FRANCAIS_SEUL if code == "en" else LETTRES_FR
        assert not lettres & set(texte.replace("âgé", "")), f"{code} : du français dans le fichier"


@pytest.mark.parametrize("code", CODES)
def test_construire_prompt_langue(code):
    i18n.definir_langue(AUTRE[code])                              # la langue de l'interface ne décide jamais
    prompt = ia.construire_prompt("Texte.", 3, "", False, langue=code)
    assert ia.NOMS_LANGUE[code][code] in prompt and "clipart:" in prompt
    assert not _placeholders(prompt)
    assert "Texte." in prompt and ia.TONS_PAR_DEFAUT[code] in prompt
    assert "- " + LIGNE_LANGUE[code].replace("{LANGUE}", ia.NOMS_LANGUE[code][code]) in prompt
    assert ia.PHRASES_DUREE[code].replace("{DUREE}", "3") in prompt
    assert re.search(r"\b20 (?:scènes|scenes|escenas)\b", prompt)                  # 3 min / 9 s par scène
    virgule = ia.construire_prompt("Texte.", 2.5, "", False, langue=code)
    assert ("2,5" in virgule) == (code != "en") and ("2.5" in virgule) == (code == "en")   # virgule décimale en français et en espagnol
    # Short : la section propre à la langue, insérée avant la liste des cliparts, la durée en secondes
    court = ia.construire_prompt("Texte.", 0.75, "", True, langue=code)
    assert not _placeholders(court)
    assert court.count(TITRE_SHORT[code]) == 1
    assert court.index(TITRE_SHORT[code]) < court.index(ia.ANCRES_CLIPARTS[code])
    assert PHRASE_SHORT[code] in court and ia.PHRASES_DUREE[code] not in court
    # hors Short, pas de section Short ; un ton donné remplace le ton par défaut
    assert TITRE_SHORT[code] not in prompt
    tonne = ia.construire_prompt("Texte.", 3, " sérieux ", langue=code)
    assert "sérieux" in tonne and ia.TONS_PAR_DEFAUT[code] not in tonne


def test_construire_prompt_repli_fichier_francais(tmp_path, monkeypatch):
    """Sans variante pour la langue, on retombe sur le fichier français, où {LANGUE} reçoit le nom français."""
    shutil.copy(ASSETS / "prompt_video.md", tmp_path / "prompt_video.md")
    monkeypatch.setattr(ia, "DOSSIER_ASSETS", tmp_path)
    monkeypatch.setattr(ia, "FICHIER_PROMPT", tmp_path / "prompt_video.md")
    assert ia.fichier_prompt("fr") == ia.fichier_prompt("en") == tmp_path / "prompt_video.md"   # variante absente
    prompt = ia.construire_prompt("Texte.", 3, "", False, langue="en")
    assert "Langue de la vidéo : anglais." in prompt and ia.TONS_PAR_DEFAUT["en"] in prompt
    assert GROUPE_ICONES["en"] in prompt and GROUPE_ICONES["fr"] not in prompt   # les listes suivent la langue visée
    monkeypatch.undo()
    assert ia.fichier_prompt("es") == ASSETS / "prompt_video.es.md"


def test_construire_prompt_langue_par_defaut():
    i18n.definir_langue("es")
    assert "Idioma del vídeo: español." in ia.construire_prompt("Texte.", 3)            # défaut : langue de l'interface
    assert GROUPE_CLIPARTS["es"] in ia.liste_cliparts_prompt()
    assert "Video language: English." in ia.construire_prompt("Texte.", 3, langue="pt_BR")     # code inconnu → anglais
    for vide in ("", None):                                                        # vide → langue de l'interface
        assert "Idioma del vídeo: español." in ia.construire_prompt("Texte.", 3, langue=vide)
    assert "(colle ici ton texte)" in ia.construire_prompt("  ", langue="fr")
    assert "(paste your text here)" in ia.construire_prompt("  ", langue="en")


def test_prompt_francais_inchange_hors_deux_retouches():
    """Le fichier français ne change qu'en deux endroits ; le prompt français reste le prompt d'origine."""
    i18n.definir_langue("fr")
    texte = _fichier("fr").read_text(encoding="utf-8")
    assert texte.count(PHRASE_SLUGS_FR) == 1 and texte.count("{LANGUE}") == 1
    assert "- " + LIGNE_LANGUE["fr"] + "\n- " + PHRASE_SLUGS_FR + "\n\n" in texte   # juste après la ligne de langue
    prompt = ia.construire_prompt("Mon texte source.", 2, "enfants")
    assert "- Langue de la vidéo : français.\n- " + PHRASE_SLUGS_FR in prompt          # rien d'autre ne change
    assert "Durée visée : environ 2 minute(s), soit à peu près 13 scènes." in prompt
    assert prompt == ia.construire_prompt("Mon texte source.", 2, "enfants", langue="fr")
    court = ia.construire_prompt("x", 0.75, short=True)
    assert PHRASE_SHORT["fr"] in court and TITRE_SHORT["fr"] in court
    assert "{SECONDES}" not in court and "{MOTS}" not in court


@pytest.mark.parametrize("code", CODES)
def test_listes_visuels_langue(code):
    """Les slugs restent en français (identifiants) ; titres de groupes et phrases d'introduction sont traduits."""
    i18n.definir_langue(AUTRE[code])
    icones, cliparts = ia.liste_icones_prompt(code), ia.liste_cliparts_prompt(code)
    assert GROUPE_ICONES[code] in icones and GROUPE_CLIPARTS[code] in cliparts
    reference = (ia.liste_icones_prompt("fr"), ia.liste_cliparts_prompt("fr"))
    assert (_slugs(icones), _slugs(cliparts)) == (_slugs(reference[0]), _slugs(reference[1]))   # mêmes slugs, même ordre
    assert len(icones.splitlines()) == len(reference[0].splitlines())
    assert len(cliparts.splitlines()) == len(reference[1].splitlines())
    assert icones.splitlines()[-1].startswith("(") and cliparts.splitlines()[-1].startswith("(")
    if code != "fr":
        assert not (FRANCAIS_SEUL if code == "en" else LETTRES_FR) & set(icones + cliparts)
    else:
        assert "si tu es sûr du nom.)" in icones and "le logiciel trouvera le plus proche.)" in cliparts
        assert "rocket" in icones and "cliparts nommés en français" in cliparts


def test_listes_visuels_defaut_langue_interface():
    i18n.definir_langue("fr")
    assert GROUPE_ICONES["fr"] in ia.liste_icones_prompt() and GROUPE_CLIPARTS["fr"] in ia.liste_cliparts_prompt()
    i18n.definir_langue("es")
    assert GROUPE_ICONES["es"] in ia.liste_icones_prompt() and GROUPE_CLIPARTS["es"] in ia.liste_cliparts_prompt()


def test_prompt_illustrations_sans_langue():
    """prompt_illustrations.md ne mentionne aucune langue (aucun texte dans les images) : ni {LANGUE} ni variante."""
    texte = (ASSETS / "prompt_illustrations.md").read_text(encoding="utf-8")
    assert "{LANGUE}" not in texte and "langue" not in texte.lower() and "language" not in texte.lower()
    assert not (ASSETS / "prompt_illustrations.en.md").exists()
    assert not (ASSETS / "prompt_illustrations.es.md").exists()


@pytest.mark.parametrize("code", CODES)
def test_prompts_illustrations_langue(code):
    i18n.definir_langue(AUTRE[code])
    p = Projet(scenes=[Scene(modele="titre", titre="Lascaux", narration="Une grotte."),
                       Scene(modele="libre", titre="Les peintures", texte="[clipart:cheval] Chevaux",
                             narration="Des chevaux sur la paroi.", illustration="Une grotte ornée")])
    attendus = {
        "fr": ["Scène : titre de chapitre, titre « Lascaux »", "Voix off : Une grotte.",
               "Scène : image et texte, titre « Les peintures »", "Texte écrit à l'écran : Chevaux",
               "Idée imposée : aucune, choisis toi-même l'image la plus parlante pour cette scène.",
               "Idée imposée : Une grotte ornée"],
        "en": ["Scene: chapter title, title “Lascaux”", "Voice-over: Une grotte.",
               "Scene: image and text, title “Les peintures”", "On-screen text: Chevaux",
               "Imposed idea: none, choose yourself the most telling image for this scene.",
               "Imposed idea: Une grotte ornée"],
        "es": ["Escena: título de capítulo, título « Lascaux »", "Voz en off: Une grotte.",
               "Escena: imagen y texto, título « Les peintures »", "Texto escrito en pantalla: Chevaux",
               "Idea impuesta: ninguna, elige tú mismo la imagen más elocuente para esta escena.",
               "Idea impuesta: Une grotte ornée"],
    }
    texte = I.prompts(p, I.preparer(p, [0, 1]), langue=code)[0]
    for attendu in attendus[code]:
        assert attendu in texte, (code, attendu)
    assert I.style_par_defaut(code) in texte and "[clipart" not in texte
    assert "Sujet de la vidéo : Lascaux" in texte                      # le fichier, lui, reste le fichier français
    blocs = texte.split("## Les scènes à illustrer")[1].split("## Livraison")[0]
    if code != "fr":
        assert not (FRANCAIS_SEUL if code == "en" else LETTRES_FR) & set(blocs.replace("Une grotte", "").replace("Chevaux", "")), code
    # prompt_image() : le corps du lot d'une image, puis la livraison automatique dans la langue
    demande = I.preparer(p, [1])[0]
    auto = I.prompt_image(p, demande, langue=code)
    corps = I.prompts(p, [demande], langue=code)[0].split("## Livraison")[0].rstrip()
    assert auto.startswith(corps)
    livraison = auto[len(corps):].strip()
    assert livraison.startswith(LIVRAISON[code][0]) and livraison.endswith(LIVRAISON[code][1])
    assert f"« {demande.cle}.png »" in livraison if code != "en" else f"“{demande.cle}.png”" in livraison
    # le style par défaut est une source anglaise : la fenêtre Illustrations affiche tr(STYLE_PAR_DEFAUT), soit en
    # français le texte d'origine du catalogue, octet pour octet
    assert I.style_par_defaut("fr") == i18n.tr(I.STYLE_PAR_DEFAUT, "fr") and I.STYLE_PAR_DEFAUT == I.style_par_defaut("en")
    assert I.style_par_defaut("fr").startswith("Illustration au style « vectoriel plat »")
