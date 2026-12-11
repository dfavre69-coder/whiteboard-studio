"""i18n : normalisation, langue du système, repli sur l'anglais, pluriels, contexte de contenu,
parité des catalogues et absence de français hors tr()."""
import json
import locale
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from whiteboard import i18n
from i18n_lint import cles_tr, chaines_hors_tr, chaines_ui_hors_tr

RACINE = Path(__file__).resolve().parent.parent

# Plages converties (fichier de whiteboard/, première ligne, dernière ligne ; fin = 10**9 pour tout le module) — les tâches suivantes l'allongent.
MODULES_COUVERTS: list[tuple[str, int, int]] = [
    ("gui.py", 1, 10**9),   # toute l'interface (parties A–E)
    ("forfait.py", 1, 10**9),
    ("rendu.py", 1, 10**9),
    ("video.py", 1, 10**9),
    ("ia.py", 1, 10**9),
    ("illustrations.py", 1, 10**9),
    ("automatique.py", 1, 10**9),
    ("tts.py", 1, 10**9),
    ("tts_worker.py", 1, 10**9),
    ("ollama.py", 1, 10**9),
    ("comfyui.py", 1, 10**9),   # runtime (11a) + installateur (11b)
    ("modeles.py", 1, 10**9),   # contenu : échantillons, fin de vidéo, titres de repli, analyseurs
    ("demo.py", 1, 10**9),      # contenu : projet de démonstration
    ("publication.py", 1, 10**9),   # contenu : titres de la fiche de publication
]
# Littéraux non anglais légitimes dans le code, un commentaire « # <module> : pourquoi » par entrée — les tâches suivantes le remplissent.
AUTORISES: set[str] = {
    # ia.py : tables de contenu du prompt, par langue (construire_prompt) — texte français ou espagnol par conception
"""
## Format Short (vidéo verticale, option activée)

Cette vidéo est un Short YouTube : écran vertical 9:16, regardé sur téléphone, en moins d'une minute (visée : {SECONDES} secondes). Ces règles remplacent les règles contraires plus haut.
- 5 à 8 scènes, rythme rapide. La narration de chaque scène fait 8 à 25 mots ; le total de la narration ne dépasse pas {MOTS} mots.
- La première scène est l'accroche : elle doit retenir le pouce dès la première seconde. Utilise le modèle "accroche" (titre = la phrase choc, 8 mots au plus, lisible d'un coup d'œil ; image = un visuel fort ; texte = précision facultative) ou, si le texte source s'y prête mieux, "chiffre" (un chiffre étonnant) ou "personnage" (une question directe au spectateur). Formules qui marchent : une promesse chiffrée (« 3 erreurs qui… »), un contre-pied (« Non, X ne… »), un secret (« Personne ne vous dit que… »), une question en « vous ». La narration de cette scène commence directement par l'accroche, sans « Bonjour » ni présentation.
- Boucle ouverte : la scène 1 pose une question ou une promesse dont la réponse n'arrive qu'à l'avant-dernière scène ; au milieu, relance l'attention une fois (« et le pire, c'est que… », « mais il y a un piège »).
- L'écran est étroit : titres de 25 caractères au plus, 3 lignes au plus dans "liste" et "etapes", 2 colonnes au plus dans "comparaison", 4 barres au plus dans "graphique", 4 dates au plus dans "chronologie".
- Une seule idée forte par scène, dite simplement ; pas de transition du type « voyons maintenant ».
- La dernière scène reste "fin" mais très courte : titre = une seule question qui pousse à commenter (8 mots au plus), texte = "" ; narration de 10 mots au plus. Pas de « abonnez-vous, likez, commentez » à rallonge : le Short rejoue en boucle, la fin doit relancer le début.
- Dans "publication", propose en plus "variantes_accroche" : deux autres phrases choc pour la scène 1, afin de tester plusieurs versions du Short.
""",  # ia.py : SECTIONS_SHORT["fr"] — section Short du prompt, par langue
    'grand public curieux, ton clair, chaleureux et pédagogique',  # ia.py : TONS_PAR_DEFAUT["fr"] — ton par défaut du prompt, par langue
    'público general curioso, tono claro, cálido y didáctico',  # ia.py : TONS_PAR_DEFAUT["es"]
    'français',  # ia.py : NOMS_LANGUE_PROMPT — nom français de la langue visée, dans le prompt français
    'francés',  # ia.py : NOMS_LANGUE["es"] — noms des langues cibles, dans le prompt espagnol
    'inglés',  # ia.py : NOMS_LANGUE["es"]
    'español',  # ia.py : NOMS_LANGUE["es"]
    """
## Formato Short (vídeo vertical, opción activada)

Este vídeo es un Short de YouTube: pantalla vertical 9:16, visto en el teléfono, en menos de un minuto (objetivo: {SECONDES} segundos). Estas reglas sustituyen a las reglas contrarias de arriba.
- De 5 a 8 escenas, ritmo rápido. La narración de cada escena tiene de 8 a 25 palabras; el total de la narración no supera las {MOTS} palabras.
- La primera escena es el gancho: debe retener el pulgar desde el primer segundo. Usa el modelo "accroche" (titre = la frase de impacto, 8 palabras como máximo, legible de un vistazo; image = un elemento visual fuerte; texte = precisión facultativa) o, si el texto fuente se presta mejor a ello, "chiffre" (una cifra sorprendente) o "personnage" (una pregunta directa al espectador). Fórmulas que funcionan: una promesa cifrada (« 3 errores que… »), un contrapié (« No, X no… »), un secreto (« Nadie le dice que… »), una pregunta con « usted ». La narración de esta escena empieza directamente con el gancho, sin « Hola » ni presentación.
- Bucle abierto: la escena 1 plantea una pregunta o una promesa cuya respuesta no llega hasta la penúltima escena; hacia la mitad, relanza la atención una vez (« y lo peor es que… », « pero hay una trampa »).
- La pantalla es estrecha: títulos de 25 caracteres como máximo, 3 líneas como máximo en "liste" y "etapes", 2 columnas como máximo en "comparaison", 4 barras como máximo en "graphique", 4 fechas como máximo en "chronologie".
- Una sola idea fuerte por escena, dicha con sencillez; sin transiciones del tipo « veamos ahora ».
- La última escena sigue siendo "fin" pero muy corta: titre = una sola pregunta que invita a comentar (8 palabras como máximo), texte = "" ; narración de 10 palabras como máximo. Nada de « suscríbete, dale like, comenta » interminable: el Short se reproduce en bucle, el final debe relanzar el principio.
- En "publication", propón además "variantes_accroche": otras dos frases de impacto para la escena 1, para probar varias versiones del Short.
""",  # ia.py : SECTIONS_SHORT["es"] — section Short du prompt, par langue
    'scènes',  # ia.py : clé « scènes » acceptée en entrée de la réponse de l'IA (donnée lue, jamais affichée)
    'liste à puces',  # illustrations.py : LIBELLES_MODELES, que gui.py affiche dans la fenêtre Illustrations
    'chiffre clé',  # illustrations.py : LIBELLES_MODELES, que gui.py affiche dans la fenêtre Illustrations
    # illustrations.py : textes que la fenêtre Illustrations (gui.py) affiche ou compare tels quels — prompt lui-même traduit par tr()
    ("Illustration au style « vectoriel plat » pour une vidéo explicative de type tableau blanc : "
     "contours noirs nets et assez épais, couleurs franches en aplats (sans dégradés ni textures), "
     "formes simples et lisibles, sujet unique centré, fond entièrement blanc, aucune ombre portée, "
     "aucun texte, aucune lettre ni chiffre dans l'image, format carré 1024 × 1024"),  # illustrations.py : STYLE_PAR_DEFAUT, que gui.py affiche et compare (fenêtre Illustrations)
}
MODULES_COUVERTS += [("cli.py", 1, 10**9)]       # toute la CLI : aide, messages, option --lang


@pytest.fixture
def catalogues_tmp(tmp_path, monkeypatch):
    """Catalogue français minimal (deux fichiers, pour vérifier la fusion) dans un dossier temporaire."""
    dossier_fr = tmp_path / "fr"
    dossier_fr.mkdir()
    (dossier_fr / "a.json").write_text(json.dumps({"Hello": "Bonjour"}), encoding="utf-8")
    (dossier_fr / "b.json").write_text(json.dumps({"Bye": "Au revoir"}), encoding="utf-8")
    monkeypatch.setattr(i18n, "DOSSIER_LOCALES", tmp_path)
    i18n.definir_langue("fr")      # vide le cache : la lecture se fait désormais dans le dossier temporaire
    return tmp_path


def _environ(monkeypatch, getlocale=(None, None), **variables):
    """Réinitialise LC_ALL, LC_MESSAGES et LANG (puis fixe ceux fournis) et le retour de locale.getlocale()."""
    for nom in ("LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(nom, raising=False)
    for nom, valeur in variables.items():
        monkeypatch.setenv(nom, valeur)
    monkeypatch.setattr(locale, "getlocale", lambda *args, resultat=getlocale: resultat)


def _faux_windows(monkeypatch, lcid):
    """Fait passer i18n pour Windows : faux ctypes dont GetUserDefaultUILanguage() renvoie lcid (ou le lève)."""
    kernel32 = SimpleNamespace(GetUserDefaultUILanguage=lambda: lcid() if callable(lcid) else lcid)
    monkeypatch.setitem(sys.modules, "ctypes", SimpleNamespace(windll=SimpleNamespace(kernel32=kernel32)))
    monkeypatch.setattr(i18n, "sys", SimpleNamespace(platform="win32"))


def test_normaliser():
    assert i18n.normaliser("fr_FR") == "fr"
    assert i18n.normaliser("es-ES") == "es"
    assert i18n.normaliser("FR") == "fr"
    assert i18n.normaliser("fr.UTF-8") == "fr"
    assert i18n.normaliser("pt_BR") == "en"
    assert i18n.normaliser("") == "en"
    assert i18n.normaliser(None) == "en"


def test_langue_systeme(monkeypatch):
    _environ(monkeypatch, LC_ALL="fr_FR.UTF-8", LANG="es_ES.UTF-8")      # LC_ALL l'emporte sur LANG
    assert i18n.langue_systeme() == "fr"
    assert i18n.resoudre_langue("") == "fr" and i18n.resoudre_langue(None) == "fr"
    _environ(monkeypatch, LC_MESSAGES="fr_FR.UTF-8", LANG="es_ES.UTF-8")  # LC_MESSAGES avant LANG
    assert i18n.langue_systeme() == "fr"
    _environ(monkeypatch, LC_ALL="", LANG="es_ES.UTF-8")                # variable vide = non renseignée
    assert i18n.langue_systeme() == "es"
    _environ(monkeypatch, LANG="es_ES.UTF-8")
    assert i18n.langue_systeme() == "es"
    assert i18n.resoudre_langue("") == "es"        # réglage vide → langue du système
    assert i18n.resoudre_langue(None) == "es"
    assert i18n.resoudre_langue("  ") == "es"       # réglage blanc aussi
    assert i18n.resoudre_langue("fr") == "fr"      # réglage explicite → c'est lui qui s'applique
    assert i18n.resoudre_langue("pt_BR") == "en"
    _environ(monkeypatch, LC_ALL="C", LANG="fr_FR.UTF-8")  # première variable renseignée fait loi (POSIX) : C → anglais
    assert i18n.langue_systeme() == "en"
    _environ(monkeypatch, LC_ALL="POSIX")
    assert i18n.langue_systeme() == "en"
    _environ(monkeypatch, LC_ALL="C", LANG="C.UTF-8")
    assert i18n.langue_systeme() == "en"
    _environ(monkeypatch, LANG="de_DE.UTF-8")
    assert i18n.langue_systeme() == "en"
    _environ(monkeypatch, getlocale=("es_ES", "UTF-8"))    # rien dans l'environnement → locale.getlocale()
    assert i18n.langue_systeme() == "es"
    # Même chose avec un nom de locale Windows : French_France.1252 → fr, Spanish_Spain → es.
    for nom_locale, attendue in ((('French_France', '1252'), "fr"), (("Spanish_Spain.1252", None), "es"),
                                 (("English_United States", "1252"), "en"), (("German_Germany", "1252"), "en")):
        _environ(monkeypatch, getlocale=nom_locale)
        assert i18n.langue_systeme() == attendue, nom_locale


def test_langue_systeme_robuste(monkeypatch):
    def getlocale_cassee(*args):
        raise ValueError("failed to parse locale info")

    monkeypatch.setattr(locale, "getlocale", getlocale_cassee)
    for variables, attendue in ({}, "en"), ({"LC_ALL": "C"}, "en"), ({"LANG": "fr_FR.UTF-8"}, "fr"):
        for nom in ("LC_ALL", "LC_MESSAGES", "LANG"):
            monkeypatch.delenv(nom, raising=False)
        for nom, valeur in variables.items():
            monkeypatch.setenv(nom, valeur)
        assert i18n.langue_systeme() in i18n.LANGUES
        assert i18n.langue_systeme() == attendue


def test_langue_systeme_windows(monkeypatch):
    """Sous Windows, dernier recours : la langue de l'interface système (faux ctypes, aucun appel réel)."""
    for lcid, attendue in ((0x040C, "fr"), (0x0C0A, "es"), (0x0409, "en"), (0x0407, "en")):   # fr-FR, es-ES, en-US, de-DE
        _environ(monkeypatch)
        _faux_windows(monkeypatch, lcid)
        assert i18n.langue_systeme() == attendue, hex(lcid)

    def _plante():
        raise OSError("appel indisponible")

    _environ(monkeypatch)
    _faux_windows(monkeypatch, _plante)
    assert i18n.langue_systeme() == "en"
    _faux_windows(monkeypatch, 0x040C)
    monkeypatch.setenv("LANG", "es_ES.UTF-8")      # l'environnement reste prioritaire sur la langue de Windows
    assert i18n.langue_systeme() == "es"
    monkeypatch.delenv("LANG")
    monkeypatch.setattr(i18n, "sys", SimpleNamespace(platform="darwin"))   # hors Windows : jamais d'appel ctypes
    assert i18n.langue_systeme() == "en"


def test_tr_repli_et_format(catalogues_tmp):
    i18n.definir_langue("en")                      # pas de catalogue anglais : repli sur le texte source
    assert i18n.tr("Hello") == "Hello"
    assert i18n.tr("Hello {name}", name="X") == "Hello X"
    assert i18n.tr("{PROMPT}") == "{PROMPT}"       # sans arguments nommés, aucune mise en forme (les accolades restent)
    i18n.definir_langue("fr")
    assert i18n.catalogue("fr") == {"Hello": "Bonjour", "Bye": "Au revoir"}   # fusion de a.json et b.json
    assert i18n.catalogue("fr") is i18n.catalogue("fr")                       # mis en cache
    assert i18n.catalogue("es") == {}                                         # dossier absent
    assert i18n.tr("Hello") == "Bonjour"
    assert i18n.tr("Bye") == "Au revoir"
    assert i18n.tr("Missing") == "Missing"
    assert i18n.tr("Hello", "es") == "Hello"                           # langue imposée, passée en positionnel
    assert i18n.tr("{texte}", texte="x") == "x"                         # « texte » est libre comme placeholder
    assert i18n.tr("Project language: {langue}", langue="fr") == "Project language: fr"   # « langue » aussi
    (catalogues_tmp / "fr" / "c.json").write_text(json.dumps({"{n} scene": "{n} scène"}), encoding="utf-8")
    assert i18n.tr("{n} scene", n=2) == "2 scene"      # encore en cache : c.json est ignoré, repli sur l'anglais formaté
    i18n.definir_langue("fr")                        # definir_langue vide le cache
    assert i18n.tr("{n} scene", n=2) == "2 scène"     # la traduction, puis la mise en forme
    i18n.definir_langue("en")
    assert i18n.tr("{n} scene", "fr", n=2) == "2 scène"   # langue en positionnel, placeholders en mots-clés


def test_catalogue_illisible(catalogues_tmp, capsys):
    """Un fichier de catalogue illisible est sauté, avec une ligne sur stderr ; les autres fichiers restent lus."""
    (catalogues_tmp / "fr" / "c.json").write_text('{"Hello": "Salut", ', encoding="utf-8")   # JSON incomplet
    (catalogues_tmp / "fr" / "d.json").write_text("42", encoding="utf-8")                      # JSON valide, mais pas un objet
    i18n.definir_langue("fr")
    assert i18n.catalogue("fr") == {"Hello": "Bonjour", "Bye": "Au revoir"}
    assert i18n.tr("Hello") == "Bonjour"
    attendues = [f"Catalogue illisible : {catalogues_tmp / 'fr' / nom}" for nom in ("c.json", "d.json")]
    assert capsys.readouterr().err.splitlines() == attendues


def test_tr_n_pluriels(catalogues_tmp):
    i18n.definir_langue("fr")
    assert i18n.tr_n("scene", "scenes", 0) == "scene"     # « 0 scène »
    assert i18n.tr_n("scene", "scenes", 1) == "scene"
    assert i18n.tr_n("scene", "scenes", 2) == "scenes"
    for code in ("en", "es"):
        i18n.definir_langue(code)
        assert i18n.tr_n("scene", "scenes", 0) == "scenes"
        assert i18n.tr_n("scene", "scenes", 1) == "scene"
        assert i18n.tr_n("scene", "scenes", 2) == "scenes"
    assert i18n.tr_n("scene", "scenes", 0, "fr") == "scene"   # la langue explicite (positionnelle) décide du pluriel
    i18n.definir_langue("en")
    assert i18n.tr_n("{n} scene", "{n} scenes", 2, n=2) == "2 scenes"


def test_langue_contenu(catalogues_tmp):
    i18n.definir_langue("en")
    with i18n.langue_contenu("fr"):
        assert i18n.langue_courante() == "fr"
        assert i18n.tr("Hello") == "Bonjour"
    assert i18n.langue_courante() == "en"
    assert i18n.tr("Hello") == "Hello"
    with i18n.langue_contenu("fr"):
        i18n.definir_langue("es")                 # definir_langue ne touche pas au contexte ouvert
        assert i18n.langue_courante() == "fr"
    assert i18n.langue_courante() == "es"
    with pytest.raises(RuntimeError):
        with i18n.langue_contenu("fr"):           # le contexte est rétabli même si le bloc lève une exception
            raise RuntimeError("échec")
    assert i18n.langue_courante() == "es"


def _placeholders(texte: str) -> set[str]:
    return set(re.findall(r"\{(\w+)\}", texte))


def _se_met_en_forme(valeur: str) -> bool:
    """Vrai si .format() accepte la valeur avec ses propres placeholders (aucune accolade isolée)."""
    try:
        valeur.format(**{p: "x" for p in _placeholders(valeur)})
    except (KeyError, IndexError, ValueError):
        return False
    return True


def test_catalogue_parity_et_cles():
    dossier_fr, dossier_es = i18n.DOSSIER_LOCALES / "fr", i18n.DOSSIER_LOCALES / "es"
    fichiers_fr = {fichier.name for fichier in dossier_fr.glob("*.json")}
    fichiers_es = {fichier.name for fichier in dossier_es.glob("*.json")}
    assert fichiers_fr == fichiers_es, f"catalogues dans une seule des deux langues : {fichiers_fr ^ fichiers_es}"
    for nom in sorted(fichiers_fr):
        fr = json.loads((dossier_fr / nom).read_text(encoding="utf-8"))
        es = json.loads((dossier_es / nom).read_text(encoding="utf-8"))
        assert set(fr) == set(es), f"{nom} : clés différentes entre fr et es : {sorted(set(fr) ^ set(es))}"
        for cle, valeur_fr in fr.items():
            valeur_es = es[cle]
            assert valeur_fr and valeur_es, f"{nom} : valeur vide pour {cle!r}"
            attendus = _placeholders(cle)     # le placeholder doit survivre dans chaque langue, sinon KeyError dans tr()
            assert attendus == _placeholders(valeur_fr) == _placeholders(valeur_es), \
                f"{nom} : placeholders différents entre la clé, fr et es pour {cle!r}"
            for langue, valeur in (("fr", valeur_fr), ("es", valeur_es)):   # une accolade isolée ferait échouer tr()
                assert _se_met_en_forme(valeur), f"{nom} ({langue}) : accolade isolée dans la valeur de {cle!r} : {valeur!r}"
    # Les clés peuvent vivre dans n'importe quel fichier de la langue (un même module peut être réparti sur
    # plusieurs fichiers, par exemple gui.json et gui_b.json) : on cherche dans le catalogue fusionné.
    fusion_fr, fusion_es = i18n.catalogue("fr"), i18n.catalogue("es")
    for module, debut, fin in MODULES_COUVERTS:
        cles = {cle for _, cle in cles_tr(RACINE / "whiteboard" / module, debut, fin)}
        manquantes = sorted(cle for cle in cles if cle not in fusion_fr or cle not in fusion_es)
        assert not manquantes, f"{module} : clés absentes des catalogues fr/es : {manquantes}"


def test_pas_de_francais_hors_tr():
    restes = [f"{module}:{ligne}: {litteral!r}"
              for module, debut, fin in MODULES_COUVERTS
              for ligne, litteral in chaines_hors_tr(RACINE / "whiteboard" / module, debut, fin)
              if litteral not in AUTORISES]
    assert not restes, "français hors tr() :\n" + "\n".join(restes)


def test_pas_de_texte_interface_hors_tr():
    restes = [f"{module}:{ligne}: {litteral!r}"
              for module, debut, fin in MODULES_COUVERTS
              for ligne, litteral in chaines_ui_hors_tr(RACINE / "whiteboard" / module, debut, fin)
              if litteral not in AUTORISES]
    assert not restes, "texte d'interface hors tr() :\n" + "\n".join(restes)


# Français « doré » : le contenu (fin de vidéo, fiche de publication) et les textes d'interface de gui.py écrits par
# l'auteur restent, octet pour octet, des valeurs du catalogue français fusionné.
FRANCAIS_DORE = (
    "Abonnez-vous", "J'aime", "Commentez", "Merci d'avoir regardé !", "TITRE (choisir, 60 caractères max.)",
    # boutons, cases, onglets, options et modèles de la fenêtre principale et de ses fenêtres
    "Dessiner avec ChatGPT (abonnement)", "Dessiner avec ComfyUI (local)", "Utiliser ComfyUI (local)",
    "▶ Tout automatiser", "Réglages IA et voix…", "Aperçu animé", "Exporter la vidéo…", "+ Ajouter ▾",
    "Dessin puis couleurs", "Dessin au trait seulement", "Glisser vers la gauche", "Coupe franche",
    "Normal (vidéo longue)", "Aucun", "Simple (groupes de mots)", "Karaoké (mot en couleur)",
    "Image et texte", "Titre de chapitre", "Fin de vidéo", "Ma première scène",
    # titres des boîtes de dialogue (filedialog, simpledialog) : « Ouvrir un projet » et les autres
    "Ouvrir un projet", "Enregistrer le projet", "Plan texte (# Titre puis texte)", "Choisir une image",
    "Choisir la voix off", "Choisir la musique de fond", "Choisir une police",
    "Dossier où écrire les narrations (01.txt, 02.txt…)", "Dossier contenant 01.wav, 02.wav…",
    "Dossier où créer la démonstration", "Enregistrer la miniature", "Exporter la vidéo", "Texte source",
    "Enregistrer le prompt", "Enregistrer le prompt des illustrations", "Zip ou images renvoyés par l'IA",
    "PNG transparent d'une main (pointe du stylo en bas à gauche)",
    "python.exe de l'environnement Qwen3-TTS", "Extrait de la voix à cloner", "Programme « {name} »",
    "Dossier de ComfyUI (ComfyUI_windows_portable…)", "python.exe qui lance ComfyUI",
    "Workflow ComfyUI au format API",
)


def test_i18n_francais_inchange():
    valeurs = set(i18n.catalogue("fr").values())
    for texte in FRANCAIS_DORE:
        assert texte in valeurs, texte


# Même clé dans deux catalogues de l'espagnol avec deux valeurs : comfyui.json et illustrations.json appartiennent à la
# consolidation 7b-2 (hors de portée de 7b-1) — à retirer dès que l'un des deux est aligné sur l'autre.
DOUBLONS_A_ALIGNER: set[tuple[str, str]] = {
    ("es", "Voice-over: {text}"),
    ("es", "None: imposed idea, title and voice-over"),     # gui.json dit « voz en off » ; comfyui.json reste à aligner
}


def _doublons_entre_fichiers(dossier: Path) -> list[tuple[str, str, str]]:
    """(clé, fichier 1, fichier 2) des clés présentes dans deux catalogues du dossier avec des valeurs différentes."""
    vues: dict[str, tuple[str, str]] = {}
    doublons = []
    for fichier in sorted(dossier.glob("*.json")):
        for cle, valeur in json.loads(fichier.read_text(encoding="utf-8")).items():
            if cle in vues and vues[cle][1] != valeur:
                doublons.append((cle, vues[cle][0], fichier.name))
            vues.setdefault(cle, (fichier.name, valeur))
    return doublons


def test_pas_de_doublons_entre_fichiers():
    """Une clé peut vivre dans plusieurs catalogues d'une langue (même valeur : toléré) mais jamais avec deux
    traductions différentes : l'une des deux s'afficherait selon l'ordre de lecture des fichiers."""
    restes = [(langue, cle, f1, f2) for langue in ("fr", "es")
              for cle, f1, f2 in _doublons_entre_fichiers(i18n.DOSSIER_LOCALES / langue)
              if (langue, cle) not in DOUBLONS_A_ALIGNER]
    assert not restes, "clés en double avec des valeurs différentes :\n" + "\n".join(map(str, restes))


def test_doublons_entre_fichiers_detectes(tmp_path):
    """Le contrôle ci-dessus voit le défaut sur un catalogue temporaire (fr/a.json et fr/b.json)."""
    dossier = tmp_path / "fr"
    dossier.mkdir()
    (dossier / "a.json").write_text(json.dumps({"Hello": "Bonjour", "Bye": "Au revoir"}), encoding="utf-8")
    (dossier / "b.json").write_text(json.dumps({"Hello": "Salut", "Bye": "Au revoir"}), encoding="utf-8")
    assert _doublons_entre_fichiers(dossier) == [("Hello", "a.json", "b.json")]     # même valeur : toléré
    assert not _doublons_entre_fichiers(i18n.DOSSIER_LOCALES / "fr")


def test_definir_langue_invalide():
    assert i18n.definir_langue("xx") == "en"
    assert i18n.langue_courante() == "en"


SOURCE_LINT = '''\
"""Module d'exemple : son docstring contient un é et n'est jamais signalé."""

MODELES = {"Étape": "step", "Chemin": None}


def _cle(dico, valeur):
    """Docstring de fonction (é), ignorée elle aussi."""
    label = i18n.tr("Étape {n}", n=valeur)
    titre = tr_n("Étape", "Étapes", valeur)
    texte = f"Étape {valeur} : ok"
    message = "Étape " + str(valeur)
    i18n.tr("Plain", "fr")
    return "OK"
'''


def test_aides_lint(tmp_path):
    """Les helpers AST : docstrings et clés de tr()/tr_n() sont épargnés, majuscules accentuées comprises."""
    chemin = tmp_path / "exemple.py"
    chemin.write_text(SOURCE_LINT, encoding="utf-8")
    assert chaines_hors_tr(chemin) == [
        (3, "Étape"),          # clé de dictionnaire
        (10, "Étape "),        # seule la partie fautive de la f-string, signalée à la ligne de la f-string
        (11, "Étape "),        # chaîne concaténée hors tr()
    ]
    assert chaines_hors_tr(chemin, debut=10, fin=11) == [(10, "Étape "), (11, "Étape ")]
    assert cles_tr(chemin) == [(8, "Étape {n}"), (9, "Étape"), (9, "Étapes"), (12, "Plain")]
    assert cles_tr(chemin, debut=9, fin=10) == [(9, "Étape"), (9, "Étapes")]


SOURCE_INTERFACE = '''\
import tkinter as tk
from tkinter import ttk, messagebox
from whiteboard.i18n import tr

ACTEURS = {"Titre": "titre"}


def _ui(fen, titre):
    ttk.Button(fen, text="Titre").pack()
    ttk.Button(fen, text=tr("Title")).pack()
    ttk.Label(fen, text=titre).pack()
    ttk.Label(fen, text="").pack()
    messagebox.showerror("Erreur", "Détail")
    messagebox.showinfo("Titre", message="Texte", detail="Détail")
    messagebox.askyesno(tr("Confirm"), "Tout effacer ?")
    ttk.Button(fen, text=f"Étape {n}").pack()
    messagebox.showerror("Erreur", f"Détail {x}")
    ttk.Button(parent, text=tr("Saved: {title}", title="Untitled")).pack()
    self.title(TITRE_APP)
    self.title("Ma fenêtre")
    self.title(tr("My window"))
'''


def test_chaines_ui_hors_tr(tmp_path):
    """Positions d'interface (text=, label=, title=, message=, detail=, messagebox.*, titre positionnel d'une
    fenêtre) : un littéral y est signalé, un appel tr()/tr_n() ou une variable non ; la chaîne vide est ignorée ;
    une f-string toujours signalée. Les arguments nommés de tr() sont des arguments de mise en forme, jamais signalés."""
    chemin = tmp_path / "exemple.py"
    chemin.write_text(SOURCE_INTERFACE, encoding="utf-8")
    assert chaines_ui_hors_tr(chemin) == [
        (9, "Titre"),        # ttk.Button(text="Titre")
        (13, "Erreur"), (13, "Détail"),      # titre et message de messagebox.showerror
        (14, "Titre"), (14, "Texte"), (14, "Détail"),   # positionnel, puis mots-clés message= et detail=
        (15, "Tout effacer ?"),              # le second argument, le premier étant un appel tr()
        (16, "<f-string> Étape "),           # ttk.Button(text=f"Étape {n}") : l'interpolation doit passer par tr(…, **kw)
        (17, "Erreur"), (17, "<f-string> Détail "),      # messagebox.showerror("Erreur", f"Détail {x}")
        (20, "Ma fenêtre"),                  # self.title("Ma fenêtre") ; TITRE_APP (variable) et tr(…) restent propres
    ]
    assert chaines_ui_hors_tr(chemin, debut=14, fin=14) == [(14, "Titre"), (14, "Texte"), (14, "Détail")]
