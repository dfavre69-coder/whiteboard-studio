"""Du texte à la vidéo avec une IA.

1. `construire_prompt()` prépare le prompt à donner à une IA (Claude, ChatGPT,
   un modèle local…) avec le texte source.
2. L'IA répond par un projet JSON ; `projet_depuis_ia()` le lit avec
   tolérance (blocs ```json, virgules en trop, icônes approximatives…).
3. `exporter_narrations()` écrit le texte de chaque voix off (01.txt, 02.txt…)
   pour la synthèse vocale ; `associer_voix()` rattache ensuite les fichiers
   audio (01.wav, 02.mp3…) aux scènes.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from . import i18n
from .i18n import langue_courante, tr
from .modeles import MODELES
from .projet import Projet, Scene
from .vecteur import (PREFIXE_CLIPART, PREFIXE_ICONE, catalogue_cliparts, catalogue_icones, chercher_cliparts,
                      chercher_icones)

DOSSIER_ASSETS = Path(__file__).parent / "assets"
FICHIER_PROMPT = DOSSIER_ASSETS / "prompt_video.md"    # le fichier français, celui de l'auteur
MOTS_PAR_SECONDE = 2.6        # débit d'une voix off posée (≈ 155 mots par minute)
SECONDES_PAR_SCENE = 9        # pour estimer le nombre de scènes
SECONDES_PAR_SCENE_SHORT = 7  # rythme plus soutenu des Shorts
DUREE_SHORT = 0.75            # durée visée par défaut d'un Short, en minutes (45 s)
FORMAT_SHORT = (1080, 1920)

# Section ajoutée au prompt d'un Short, dans la langue du fichier de prompt (le texte français est celui d'origine).
SECTIONS_SHORT = {
    "fr": """
## Format Short (vidéo verticale, option activée)

Cette vidéo est un Short YouTube : écran vertical 9:16, regardé sur téléphone, en moins d'une minute (visée : {SECONDES} secondes). Ces règles remplacent les règles contraires plus haut.
- 5 à 8 scènes, rythme rapide. La narration de chaque scène fait 8 à 25 mots ; le total de la narration ne dépasse pas {MOTS} mots.
- La première scène est l'accroche : elle doit retenir le pouce dès la première seconde. Utilise le modèle "accroche" (titre = la phrase choc, 8 mots au plus, lisible d'un coup d'œil ; image = un visuel fort ; texte = précision facultative) ou, si le texte source s'y prête mieux, "chiffre" (un chiffre étonnant) ou "personnage" (une question directe au spectateur). Formules qui marchent : une promesse chiffrée (« 3 erreurs qui… »), un contre-pied (« Non, X ne… »), un secret (« Personne ne vous dit que… »), une question en « vous ». La narration de cette scène commence directement par l'accroche, sans « Bonjour » ni présentation.
- Boucle ouverte : la scène 1 pose une question ou une promesse dont la réponse n'arrive qu'à l'avant-dernière scène ; au milieu, relance l'attention une fois (« et le pire, c'est que… », « mais il y a un piège »).
- L'écran est étroit : titres de 25 caractères au plus, 3 lignes au plus dans "liste" et "etapes", 2 colonnes au plus dans "comparaison", 4 barres au plus dans "graphique", 4 dates au plus dans "chronologie".
- Une seule idée forte par scène, dite simplement ; pas de transition du type « voyons maintenant ».
- La dernière scène reste "fin" mais très courte : titre = une seule question qui pousse à commenter (8 mots au plus), texte = "" ; narration de 10 mots au plus. Pas de « abonnez-vous, likez, commentez » à rallonge : le Short rejoue en boucle, la fin doit relancer le début.
- Dans "publication", propose en plus "variantes_accroche" : deux autres phrases choc pour la scène 1, afin de tester plusieurs versions du Short.
""",
    "en": """
## Short format (vertical video, option enabled)

This video is a YouTube Short: vertical 9:16 screen, watched on a phone, in under a minute (target: {SECONDES} seconds). These rules replace the contrary rules above.
- 5 to 8 scenes, fast pace. The narration of each scene runs 8 to 25 words; the total narration does not exceed {MOTS} words.
- The first scene is the hook: it must stop the thumb within the very first second. Use the "accroche" layout (titre = the punchline, 8 words at most, readable at a glance; image = a strong visual; texte = optional clarification) or, if the source text lends itself better to it, "chiffre" (an astonishing figure) or "personnage" (a direct question to the viewer). Formulas that work: a quantified promise (“ 3 mistakes that… ”), a contrarian take (“ No, X doesn't… ”), a secret (“ Nobody tells you that… ”), a question with “ you ”. The narration of this scene starts directly with the hook, without “ Hello ” or any introduction.
- Open loop: scene 1 poses a question or a promise whose answer only arrives at the second-to-last scene; in the middle, re-engage attention once (“ and the worst part is… ”, “ but there is a catch ”).
- The screen is narrow: titles of 25 characters at most, 3 lines at most in "liste" and "etapes", 2 columns at most in "comparaison", 4 bars at most in "graphique", 4 dates at most in "chronologie".
- One strong idea per scene, said simply; no transition of the “ now let's see ” kind.
- The last scene remains "fin" but very short: titre = a single question that pushes to comment (8 words at most), texte = "" ; narration of 10 words at most. No drawn-out “ subscribe, like, comment ”: the Short loops, the ending must relaunch the beginning.
- In "publication", also propose "variantes_accroche": two other punchlines for scene 1, in order to test several versions of the Short.
""",
    "es": """
## Formato Short (vídeo vertical, opción activada)

Este vídeo es un Short de YouTube: pantalla vertical 9:16, visto en el teléfono, en menos de un minuto (objetivo: {SECONDES} segundos). Estas reglas sustituyen a las reglas contrarias de arriba.
- De 5 a 8 escenas, ritmo rápido. La narración de cada escena tiene de 8 a 25 palabras; el total de la narración no supera las {MOTS} palabras.
- La primera escena es el gancho: debe retener el pulgar desde el primer segundo. Usa el modelo "accroche" (titre = la frase de impacto, 8 palabras como máximo, legible de un vistazo; image = un elemento visual fuerte; texte = precisión facultativa) o, si el texto fuente se presta mejor a ello, "chiffre" (una cifra sorprendente) o "personnage" (una pregunta directa al espectador). Fórmulas que funcionan: una promesa cifrada (« 3 errores que… »), un contrapié (« No, X no… »), un secreto (« Nadie le dice que… »), una pregunta con « usted ». La narración de esta escena empieza directamente con el gancho, sin « Hola » ni presentación.
- Bucle abierto: la escena 1 plantea una pregunta o una promesa cuya respuesta no llega hasta la penúltima escena; hacia la mitad, relanza la atención una vez (« y lo peor es que… », « pero hay una trampa »).
- La pantalla es estrecha: títulos de 25 caracteres como máximo, 3 líneas como máximo en "liste" y "etapes", 2 columnas como máximo en "comparaison", 4 barras como máximo en "graphique", 4 fechas como máximo en "chronologie".
- Una sola idea fuerte por escena, dicha con sencillez; sin transiciones del tipo « veamos ahora ».
- La última escena sigue siendo "fin" pero muy corta: titre = una sola pregunta que invita a comentar (8 palabras como máximo), texte = "" ; narración de 10 palabras como máximo. Nada de « suscríbete, dale like, comenta » interminable: el Short se reproduce en bucle, el final debe relanzar el principio.
- En "publication", propón además "variantes_accroche": otras dos frases de impacto para la escena 1, para probar varias versiones del Short.
""",
}
EXTENSIONS_AUDIO = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac", ".opus"}

# Titres de groupes (clés anglaises, traduites dans le prompt) ; les noms d'icônes, eux, sont des identifiants.
ICONES_PROMPT = {
    "ideas and thinking": "bulb brain puzzle question-mark help-circle info-circle search zoom-in eye sparkles "
                          "wand target focus-2 compass",
    "people": "user users users-group user-check user-plus friends heart-handshake man woman school "
                 "mood-smile mood-happy mood-sad mood-angry hand-stop hand-finger thumb-up thumb-down speakerphone",
    "work and business": "briefcase building building-store building-factory building-bank presentation "
                             "presentation-analytics report report-money file-text file-certificate checklist "
                             "list-check clipboard-list calendar calendar-event clock hourglass alarm stopwatch "
                             "businessplan tie award trophy medal certificate",
    "money": "cash coin coins currency-euro currency-dollar wallet pig-money receipt shopping-cart shopping-bag "
              "discount credit-card gift tag",
    "data and progress": "chart-bar chart-line chart-pie chart-arrows-vertical chart-dots trending-up trending-down "
                          "arrow-up-right arrow-down-right percentage math-function scale stairs-up stairs ladder "
                          "flag flag-2",
    "technology": "device-desktop device-laptop device-mobile device-tablet wifi world-www cloud database server "
                   "code terminal-2 cpu robot rocket api lock lock-open key shield shield-check fingerprint "
                   "password settings adjustments tool tools plug bolt battery-charging",
    "communication": "message message-circle messages mail send phone bell bell-ringing share link microphone "
                     "headphones video camera photo news book book-2 notebook pencil writing",
    "nature and world": "world map map-pin route road home building-skyscraper tree trees plant plant-2 leaf flower "
                       "sun moon cloud cloud-rain snowflake flame droplet wind mountain beach planet recycle",
    "health and daily life": "heart heart-rate-monitor stethoscope pill vaccine first-aid-kit apple coffee "
                                "tools-kitchen-2 bed run bike walk ball-football barbell yoga",
    "transport": "car bus train plane ship truck scooter gas-station parking",
    "symbols": "check x plus minus equal arrow-right arrow-left arrow-up arrow-down arrows-exchange refresh "
                "repeat infinity star alert-triangle ban circle-check circle-x",
    "science and school": "flask atom microscope dna telescope math calculator ruler-2 abacus globe history "
                        "hourglass-high",
    "leisure": "music movie device-gamepad palette brush ticket confetti balloon cake",
}


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------
def liste_icones_prompt(langue: str | None = None) -> str:
    """Les icônes proposées à l'IA, titres de groupes et phrase de présentation dans `langue` (défaut : interface)."""
    cat = catalogue_icones()
    lignes = []
    for groupe, noms in ICONES_PROMPT.items():
        valides = [n for n in dict.fromkeys(noms.split()) if n in cat]
        lignes.append(f"- {tr(groupe, langue)} : {', '.join(valides)}")
    lignes.append(tr("(The library contains about 4,800 more, named in English like above: "
                     "you may use others if you are sure of the name.)", langue))
    return "\n".join(lignes)


# Même chose pour les cliparts : les slugs restent en français, ce sont des identifiants.
CLIPARTS_PROMPT = {
    "people and professions": "bebe enfant garcon fille adulte personne-agee professionnel-de-la-sante-tous-genres "
                            "etudiant-tous-genres informaticien-tous-genres cuisinier-tous-genres fermier-tous-genres "
                            "ouvrier-tous-genres employe-de-bureau-tous-genres mecanicien-tous-genres pompier policier "
                            "astronaute artiste juge detective poignee-de-main applaudissements pouce-vers-le-haut "
                            "pouce-vers-le-bas biceps-contracte cerveau oeil oreille",
    "emotions": "visage-souriant visage-riant-aux-larmes visage-pensif visage-decu visage-en-colere visage-ebahi "
                "visage-qui-hurle-de-peur visage-endormi visage-souriant-avec-yeux-en-forme-de-coeur coeur-rouge "
                "coeur-brise etoile-brillante cent-points bulle-de-pensee explosion",
    "animals": "abeille chat chien lapin ours panda koala singe tete-de-lion tigre cheval vache cochon mouton poule "
               "oiseau aigle chouette pingouin poisson dauphin baleine requin tortue grenouille serpent papillon "
               "fourmi coccinelle araignee escargot t-rex",
    "nature and weather": "arbre-a-feuilles-caduques conifere palmier cactus fleur-de-cerisier tournesol rose plante-en-pot "
                       "feuille-d-erable champignon soleil nuage soleil-derriere-les-nuages nuage-avec-pluie "
                       "nuage-avec-eclair flocon arc-en-ciel goutte-d-eau feu vague tornade "
                       "globe-tourne-sur-l-afrique-et-l-europe montagne volcan plage-avec-parasol croissant-de-lune etoile",
    "food": "pomme-rouge banane raisin fraise citron pasteque carotte brocoli tomate pain part-de-fromage oeuf "
                  "pizza hamburger frites gateau-d-anniversaire cookie barre-chocolatee pot-de-miel boisson-chaude "
                  "theiere verre-de-lait",
    "objects": "ampoule ordinateur-portable ordinateur-de-bureau telephone-portable telephone clavier livres livre-ouvert "
              "carnet crayon stylo trombone ciseaux calendrier horloge sablier reveil cadenas-ferme cle "
              "loupe-orientee-a-gauche microscope telescope aimant pile cable-avec-fiche-electrique boite-a-outils "
              "marteau cle-a-molette roue-dentee boussole carte-du-monde bagage cartable lunettes appareil-photo camera "
              "micro casque televiseur radio cadeau enveloppe colis graphique-en-hausse graphique-en-baisse piece "
              "sac-plein-d-argent billet-en-euros carte-bancaire balance-a-poids seringue thermometre",
    "places and transport": "maison immeuble-de-bureaux ecole hopital usine banque grand-magasin chateau stade tente "
                           "voiture bus velo moto camion-de-livraison train avion fusee navire helicoptere "
                           "feu-tricolore-vertical autoroute",
    "activities": "trophee medaille-d-or ballon-de-football tennis jeu-video piece-de-puzzle palette-de-peinture guitare "
                 "piano dans-le-mille confettis ballon-gonflable",
    "symbols": "coche bouton-coche croix symbole-d-avertissement sens-interdit symbole-recyclage",
}


def liste_cliparts_prompt(langue: str | None = None) -> str:
    """Les cliparts proposés à l'IA, titres de groupes et phrase de présentation dans `langue` (défaut : interface)."""
    cat = catalogue_cliparts()
    lignes = []
    for groupe, noms in CLIPARTS_PROMPT.items():
        valides = [n for n in dict.fromkeys(noms.split()) if n in cat]
        if valides:
            lignes.append(f"- {tr(groupe, langue)} : {', '.join(valides)}")
    lignes.append(tr("(The library contains {n} cliparts named in French like above: "
                     "you may use others, the software will find the closest.)", langue, n=len(cat)))
    return "\n".join(lignes)


# Ce qui suit la langue visée dans le prompt ; {LANGUE} reçoit le nom de la langue visée écrit dans la langue du
# fichier de prompt (un prompt français nomme l'anglais « anglais », un prompt anglais « English »).
NOMS_LANGUE_PROMPT = {"fr": "français", "en": "anglais", "es": "espagnol"}   # noms français, pour le fichier français
NOMS_LANGUE = {
    "fr": NOMS_LANGUE_PROMPT,
    "en": {"fr": "French", "en": "English", "es": "Spanish"},
    "es": {"fr": "francés", "en": "inglés", "es": "español"},
}
TONS_PAR_DEFAUT = {
    "fr": "grand public curieux, ton clair, chaleureux et pédagogique",
    "en": "a curious general audience, clear, warm and educational tone",
    "es": "público general curioso, tono claro, cálido y didáctico",
}
# Phrases du fichier de prompt sur lesquelles porte la « chirurgie » du Short : elles suivent la langue du fichier.
PHRASES_DUREE = {"fr": "environ {DUREE} minute(s)", "en": "about {DUREE} minute(s)", "es": "alrededor de {DUREE} minuto(s)"}
PHRASES_DUREE_SHORT = {"fr": "environ {SECONDES} secondes (Short vertical)", "en": "about {SECONDES} seconds (vertical Short)",
                       "es": "alrededor de {SECONDES} segundos (Short vertical)"}
ANCRES_CLIPARTS = {"fr": "## Cliparts en couleur disponibles", "en": "## Color cliparts available",
                   "es": "## Cliparts en color disponibles"}
SEPARATEUR_DECIMAL = {"fr": ",", "en": ".", "es": ","}   # typographie espagnole : 2,5


def fichier_prompt(langue: str) -> Path:
    """Le fichier de prompt d'une langue : prompt_video.<langue>.md s'il existe, sinon le fichier français."""
    variante = DOSSIER_ASSETS / f"prompt_video.{langue}.md"
    return variante if variante.is_file() else FICHIER_PROMPT


def construire_prompt(texte: str, duree_minutes: float = 3, ton: str = "", short: bool = False,
                      langue: str | None = None) -> str:
    """Le prompt à donner à l'IA, dans `langue` (par défaut : la langue de l'interface).

    Le fichier de prompt de cette langue sert quand il existe (prompt_video.en.md, prompt_video.es.md), sinon le
    fichier français. La langue visée décide de {LANGUE}, {TON} et des listes de visuels ; la langue du fichier,
    de la virgule décimale et des phrases remplacées en mode Short (absentes d'un fichier : rien n'est remplacé).
    """
    from . import personnages as P
    langue = i18n.normaliser(langue) if langue else i18n.langue_courante()
    fichier = fichier_prompt(langue)
    langue_fichier = langue if fichier != FICHIER_PROMPT else "fr"
    modele = fichier.read_text(encoding="utf-8")
    if short:
        duree_minutes = min(duree_minutes, 1.0)
        secondes = int(round(duree_minutes * 60))
        section = (SECTIONS_SHORT.get(langue_fichier, SECTIONS_SHORT["fr"]).replace("{SECONDES}", str(secondes))
                   .replace("{MOTS}", str(int(secondes * MOTS_PAR_SECONDE * 0.85))))
        ancre = ANCRES_CLIPARTS[langue_fichier]
        modele = modele.replace(ancre, section.strip() + "\n\n" + ancre, 1)
        modele = modele.replace(PHRASES_DUREE[langue_fichier],
                                PHRASES_DUREE_SHORT[langue_fichier].replace("{SECONDES}", str(secondes)))
        nb = max(5, min(8, round(duree_minutes * 60 / SECONDES_PAR_SCENE_SHORT)))
    else:
        nb = max(3, round(duree_minutes * 60 / SECONDES_PAR_SCENE))
    remplacements = {
        "{DUREE}": f"{duree_minutes:g}".replace(".", SEPARATEUR_DECIMAL[langue_fichier]),
        "{NB_SCENES}": str(nb),
        "{TON}": ton.strip() or TONS_PAR_DEFAUT.get(langue, TONS_PAR_DEFAUT["fr"]),
        "{LANGUE}": NOMS_LANGUE.get(langue_fichier, NOMS_LANGUE["fr"]).get(langue, langue),
        "{ICONES}": liste_icones_prompt(langue),
        "{CLIPARTS}": liste_cliparts_prompt(langue),
        "{EMOTIONS}": ", ".join(P.CHOIX_EMOTION),
        "{COIFFURES}": ", ".join(P.CHOIX_COIFFURE),
        "{BARBES}": ", ".join(P.CHOIX_PILOSITE),
        "{ACCESSOIRES}": ", ".join(P.CHOIX_ACCESSOIRE),
        "{PEAUX}": ", ".join(P.CHOIX_PEAU),
        "{VETEMENTS}": ", ".join(P.CHOIX_VETEMENT),
        "{TEXTE}": texte.strip() or tr("(paste your text here)", langue),
    }
    for cle, valeur in remplacements.items():
        modele = modele.replace(cle, valeur)
    return modele


# ---------------------------------------------------------------------------
# Lecture de la réponse
# ---------------------------------------------------------------------------
class ReponseIllisible(ValueError):
    pass


def _sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


SYNONYMES = {
    "libre": "libre", "image": "libre", "illustration": "libre", "image-texte": "libre", "imageettexte": "libre",
    "titre": "titre", "title": "titre", "chapitre": "titre", "intro": "titre", "introduction": "titre",
    "accroche": "accroche", "hook": "accroche", "accrocheshort": "accroche", "choc": "accroche",
    "liste": "liste", "list": "liste", "puces": "liste", "listeapuces": "liste", "bullets": "liste",
    "etapes": "etapes", "etape": "etapes", "steps": "etapes", "processus": "etapes",
    "etapesreliees": "etapes",
    "graphique": "graphique", "barres": "graphique", "histogramme": "graphique", "diagramme": "graphique",
    "graphiqueenbarres": "graphique", "chart": "graphique", "graph": "graphique",
    "proportion": "proportion", "pictogrammes": "proportion", "pictogramme": "proportion", "ratio": "proportion",
    "pourcentage": "proportion",
    "chronologie": "chronologie", "frise": "chronologie", "frisechronologique": "chronologie",
    "timeline": "chronologie", "dates": "chronologie",
    "personnage": "personnage", "dialogue": "personnage", "bulle": "personnage", "personnagequiparle": "personnage",
    "character": "personnage",
    "comparaison": "comparaison", "comparison": "comparaison", "versus": "comparaison", "vs": "comparaison",
    "chiffre": "chiffre", "chiffrecle": "chiffre", "nombre": "chiffre", "statistique": "chiffre", "stat": "chiffre",
    "number": "chiffre",
    "citation": "citation", "quote": "citation",
    "fin": "fin", "outro": "fin", "conclusion": "fin", "end": "fin", "findevideo": "fin",
}


def extraire_json(reponse: str):
    """Trouve et lit le JSON d'une réponse d'IA, même entouré de texte ou un peu abîmé."""
    texte = reponse.strip().lstrip("﻿")
    bloc = re.search(r"```(?:json)?\s*(.*?)```", texte, re.S | re.I)
    if bloc:
        texte = bloc.group(1).strip()
    debuts = [i for i in (texte.find("{"), texte.find("[")) if i >= 0]
    if not debuts:
        raise ReponseIllisible(tr("No JSON found in the response."))
    debut = min(debuts)
    fin = max(texte.rfind("}"), texte.rfind("]"))
    texte = texte[debut:fin + 1]
    essais = [texte]
    repare = re.sub(r"^\s*//.*$", "", texte, flags=re.M)          # commentaires //
    repare = re.sub(r",(\s*[}\]])", r"\1", repare)                 # virgules finales
    repare = repare.replace("“", '"').replace("”", '"')            # guillemets typographiques
    essais.append(repare)
    erreur = None
    for e in essais:
        try:
            return json.loads(e)
        except json.JSONDecodeError as err:
            erreur = err
        try:  # retours à la ligne bruts dans les chaînes
            return json.loads(e, strict=False)
        except json.JSONDecodeError as err:
            erreur = err
    raise ReponseIllisible(tr("Invalid JSON: {error}", error=erreur))


def resoudre_icone(nom: str) -> str | None:
    """Nom d'icône existant le plus proche, ou None."""
    cat = catalogue_icones()
    n = nom.strip().lower().removeprefix(PREFIXE_ICONE).strip().replace(" ", "-").replace("_", "-")
    n = n.removeprefix("ti-").removeprefix("icon-")
    if n in cat:
        return n
    generiques = {"icon", "icone", "icons", "ti", "outline", "filled", "line", "svg", "logo", "symbol"}
    mots = [m for m in n.split("-") if m and m not in generiques] or ["?"]
    # le nom principal est souvent le dernier mot en anglais (« kitchen-timer » → « timer »)
    for essai in (n, " ".join(mots), mots[-1], mots[0]):
        if len(essai) < 4:
            continue
        trouves = chercher_icones(essai, limite=1)
        if trouves:
            return trouves[0]
    return None


def _visuel(valeur: str, remarques: list[str], ou: str) -> str:
    valeur = (valeur or "").strip()
    if not valeur:
        return ""
    if valeur.lower().startswith("personne:"):
        return "personne:" + valeur[len("personne:"):].strip()
    if "+" in valeur and not Path(valeur).exists():
        # composition : premier visuel + autres visuels ou pastilles
        from .vecteur import PASTILLES, _sans_accents
        parties = [p.strip() for p in valeur.split("+") if p.strip()]
        base = _visuel(parties[0], remarques, ou)
        if not base:
            return ""
        ajouts = []
        for p in parties[1:]:
            cle = _sans_accents(p)
            if cle in PASTILLES:
                ajouts.append(cle)
                continue
            v = _visuel(p if p.startswith(("icone:", "clipart:", "personne:")) else PREFIXE_CLIPART + p,
                        remarques, ou)
            if v:
                ajouts.append(v)
        return "+".join([base] + ajouts)
    if re.search(r"[\\/]|\.(svg|png|jpe?g|webp|bmp|gif)$", valeur, re.I):
        if Path(valeur).exists():
            return valeur
        remarques.append(tr("{where}: file “{name}” not found, visual removed.", where=ou, name=valeur))
        return ""
    if valeur.lower().startswith(PREFIXE_CLIPART):
        brut = valeur[len(PREFIXE_CLIPART):].strip()
        nom = resoudre_clipart(brut)
        if nom is None:
            # pas de clipart approchant : une icône au trait fera l'affaire
            icone = resoudre_icone(brut)
            if icone is None:
                remarques.append(tr("{where}: clipart “{name}” unknown, removed.", where=ou, name=brut))
                return ""
            remarques.append(tr("{where}: clipart “{name}” unknown, replaced by the icon “{icon}”.",
                               where=ou, name=brut, icon=icone))
            return PREFIXE_ICONE + icone
        if nom != brut:
            remarques.append(tr("{where}: clipart “{name}” replaced by “{replacement}”.", where=ou, name=brut,
                               replacement=nom))
        return PREFIXE_CLIPART + nom
    nom = resoudre_icone(valeur)
    if nom is None:
        clip = resoudre_clipart(valeur.lower().removeprefix(PREFIXE_ICONE))
        if clip is not None:
            remarques.append(tr("{where}: “{name}” replaced by the clipart “{clip}”.", where=ou, name=valeur,
                               clip=clip))
            return PREFIXE_CLIPART + clip
        remarques.append(tr("{where}: icon “{name}” unknown, removed.", where=ou, name=valeur))
        return ""
    brut = valeur.lower().removeprefix(PREFIXE_ICONE).strip()
    if nom != brut:
        remarques.append(tr("{where}: icon “{name}” replaced by “{replacement}”.", where=ou, name=brut,
                           replacement=nom))
    return PREFIXE_ICONE + nom


def resoudre_clipart(nom: str) -> str | None:
    """Nom de clipart existant le plus proche, ou None."""
    cat = catalogue_cliparts()
    n = nom.strip().lower().removeprefix(PREFIXE_CLIPART).strip().replace(" ", "-").replace("_", "-")
    if n in cat:
        return n
    generiques = {"icon", "icone", "icons", "clipart", "image", "emoji", "svg", "logo"}
    mots = [m for m in n.split("-") if m and m not in generiques] or ["?"]
    singulier = " ".join(re.sub(r"(?<=\w{3})[sx]$", "", m) for m in mots)  # « abeilles » → « abeille »
    for essai in (singulier, singulier.split()[0]):
        if essai.replace(" ", "-") in cat:
            return essai.replace(" ", "-")
    for essai in (" ".join(mots), singulier, mots[0], singulier.split()[0]):
        if len(essai) < 4:
            continue
        trouves = chercher_cliparts(essai, limite=1)
        if trouves:
            return trouves[0]
    return None


def _texte(valeur, remarques: list[str], ou: str) -> str:
    if isinstance(valeur, list):
        valeur = "\n".join(str(v) for v in valeur)
    lignes = []
    for ligne in str(valeur or "").replace("\\n", "\n").split("\n"):
        m = re.match(r"^(\s*)\[([^\]]+)\](.*)$", ligne)
        if m:
            vis = _visuel(m.group(2), remarques, ou)
            if vis.startswith(PREFIXE_ICONE):
                ligne = f"{m.group(1)}[{vis[len(PREFIXE_ICONE):]}]{m.group(3)}"
            elif vis:
                ligne = f"{m.group(1)}[{vis}]{m.group(3)}"
            else:
                ligne = f"{m.group(1)}{m.group(3).strip()}"
        lignes.append(ligne.rstrip())
    return "\n".join(lignes).strip()


def duree_estimee(narration: str, short: bool = False) -> tuple[float, float]:
    """(durée du dessin, pause) estimées d'après la longueur de la narration."""
    mots = len(narration.split())
    total = mots / MOTS_PAR_SECONDE + (0.5 if short else 0.8)
    pause = 1.0 if short else 1.5
    return max(2.0 if short else 2.5, round(total - pause - 0.35, 1)), pause


def duree_totale(projet: Projet) -> float:
    """Durée approximative de la vidéo, en secondes (voix off non mesurées : estimation par la narration)."""
    from .rendu import DUREE_ENTREE, DUREE_TRANSITION
    total = sum(DUREE_ENTREE + s.duree_dessin + s.pause for s in projet.scenes)
    if projet.transition != "coupe":
        total += DUREE_TRANSITION * max(0, len(projet.scenes) - 1)
    return total


def projet_depuis_ia(reponse: str, base: Projet | None = None, short: bool = False) -> tuple[Projet, list[str]]:
    """Construit un projet (réglages et langue de `base` conservés) à partir de la réponse d'une IA.

    Renvoie (projet, remarques sur les corrections effectuées).
    """
    donnees = extraire_json(reponse)
    if isinstance(donnees, dict):
        brutes = donnees.get("scenes") or donnees.get("scènes") or donnees.get("Scenes")
        if brutes is None and ("modele" in donnees or "titre" in donnees):
            brutes = [donnees]
    else:
        brutes = donnees
    if not isinstance(brutes, list) or not brutes:
        raise ReponseIllisible(tr("The response does not contain a “scenes” list."))

    projet = Projet.depuis_dict(base.vers_dict()) if base is not None else Projet()
    projet.langue = base.langue if base is not None else langue_courante()   # celle du projet de départ, sinon de l'interface
    projet.scenes = []
    remarques: list[str] = []
    if isinstance(donnees, dict):
        from .publication import normaliser_publication
        pub = normaliser_publication(donnees.get("publication"))
        titre_video = str(donnees.get("titre_video") or "").strip()
        if titre_video and not pub.get("titres_youtube"):
            pub["titres_youtube"] = [titre_video]
        if pub:
            projet.publication = pub
    for i, brute in enumerate(brutes, start=1):
        if not isinstance(brute, dict):
            remarques.append(tr("Scene {n} ignored (unexpected format).", n=i))
            continue
        d = {_sans_accents(str(k)).lower().strip(): v for k, v in brute.items()}
        ou = tr("Scene {n}", n=i)
        code_brut = _sans_accents(str(d.get("modele") or d.get("model") or d.get("type") or "libre"))
        code = SYNONYMES.get(re.sub(r"[^a-z]", "", code_brut.lower()), None)
        if code is None:
            remarques.append(tr("{where}: model “{name}” unknown, replaced by “libre”.", where=ou,
                               name=code_brut))
            code = "libre"
        narration = str(d.get("narration") or d.get("voix") or d.get("voixoff") or d.get("voice") or "").strip()
        scene = Scene(
            modele=code,
            titre=str(d.get("titre") or d.get("title") or "").strip(),
            texte=_texte(d.get("texte") or d.get("text") or d.get("items") or "", remarques, ou),
            image=_visuel(str(d.get("image") or d.get("icone") or d.get("visuel") or d.get("icon") or ""),
                          remarques, ou),
            narration=narration,
            illustration=str(d.get("illustration") or d.get("image_ia") or d.get("prompt_image")
                             or d.get("illustration_ia") or "").strip(),
        )
        if narration:
            scene.duree_dessin, scene.pause = duree_estimee(narration, short)
        elif short:
            scene.duree_dessin, scene.pause = 3.0, 1.0
        projet.scenes.append(scene)
    if not projet.scenes:
        raise ReponseIllisible(tr("No usable scene in the response."))
    if short:
        regler_short(projet)
    return projet, remarques


def regler_short(projet: Projet) -> Projet:
    """Réglages d'un Short : format vertical, rythme nerveux, coupes franches, sous-titres karaoké."""
    projet.largeur, projet.hauteur = FORMAT_SHORT
    projet.rythme = "short"
    projet.transition = "coupe"        # toute transition est du temps mort sur téléphone
    if not projet.sous_titres:
        projet.sous_titres = "karaoke"  # beaucoup de Shorts sont regardés sans le son
    return projet


# ---------------------------------------------------------------------------
# Texte défilant (sans IA)
# ---------------------------------------------------------------------------
MOTS_PAR_SCENE_DEFIL = 70   # ≈ 30 s de lecture : une voix off de synthèse reste fiable à cette longueur


def _phrases(paragraphe: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.!?…])\s+", paragraphe.strip()) if p]


def _nettoyer_markdown(texte: str) -> str:
    """Retire la mise en forme Markdown (gras, italique, titres) qui serait affichée et lue telle quelle."""
    lignes = []
    for l in texte.split("\n"):
        l = re.sub(r"^\s{0,3}#{1,6}\s+", "", l)                    # # Titre
        l = re.sub(r"^(\s*)[-*+]\s+", r"\1• ", l)                   # - puce
        l = re.sub(r"(\*\*|__)(.+?)\1", r"\2", l)                    # **gras**
        l = re.sub(r"(?<![\w*])[*_](?!\s)(.+?)(?<!\s)[*_](?![\w*])", r"\1", l)  # *italique*
        lignes.append(l)
    return "\n".join(lignes)


def decouper_texte_defilant(texte: str, mots_max: int = MOTS_PAR_SCENE_DEFIL) -> list[str]:
    """Découpe un texte de n'importe quelle longueur en passages d'environ `mots_max` mots.

    Les coupures tombent entre deux paragraphes, sinon entre deux phrases ; une phrase
    n'est jamais coupée. Les paragraphes d'un même passage restent séparés par une ligne vide.
    """
    texte = _nettoyer_markdown(texte.replace("\r\n", "\n")).strip()
    # Un retour à la ligne simple est une coupure de mise en page (fichier texte), sauf devant une puce.
    paragraphes = [re.sub(r"[ \t]*\n[ \t]*(?!• |\d+[.)] )", " ", p).strip() for p in re.split(r"\n\s*\n", texte)]
    passages: list[str] = []
    courant: list[str] = []      # paragraphes du passage en cours
    mots = 0

    def clore():
        nonlocal courant, mots
        if courant:
            passages.append("\n\n".join(courant))
        courant, mots = [], 0

    for para in (p for p in paragraphes if p):
        n = len(para.split())
        if mots and mots + n > mots_max:
            clore()
        if n <= mots_max:
            courant.append(para)
            mots += n
            continue
        # paragraphe trop long : on le coupe entre deux phrases
        morceau: list[str] = []
        for ph in _phrases(para):
            k = len(ph.split())
            if morceau and mots + k > mots_max:
                courant.append(" ".join(morceau))
                clore()
                morceau = []
            morceau.append(ph)
            mots += k
        if morceau:
            courant.append(" ".join(morceau))
    clore()
    return passages


def projet_texte_defilant(texte: str, base: Projet | None = None, short: bool = False,
                          titre: str = "") -> Projet:
    """Le texte devient une suite de scènes « texte défilant » ; chaque passage est aussi la narration.

    Réglages et langue viennent de `base` (sinon : la langue de l'interface).
    """
    passages = decouper_texte_defilant(texte)
    if not passages:
        raise ReponseIllisible(tr("The text is empty."))
    projet = Projet.depuis_dict(base.vers_dict()) if base is not None else Projet()
    projet.langue = base.langue if base is not None else langue_courante()
    projet.scenes = []
    for i, passage in enumerate(passages):
        scene = Scene(modele="libre", titre=titre if i == 0 else "", texte=passage, narration=passage,
                      defilement=True)
        mots = len(passage.split())
        scene.pause = 1.0
        scene.duree_dessin = max(2.0, round(mots / MOTS_PAR_SECONDE + 1.0 - scene.pause, 1))
        projet.scenes.append(scene)
    if short:
        regler_short(projet)
        projet.sous_titres = ""       # le texte est déjà à l'écran
    if projet.transition in ("glisser", "coupe"):
        projet.transition = "fondu"   # d'un passage à l'autre, un fondu reste discret
    return projet

# ---------------------------------------------------------------------------
# Voix off
# ---------------------------------------------------------------------------
def exporter_narrations(projet: Projet, dossier: str | Path) -> int:
    """Écrit 01.txt, 02.txt… (une narration par scène) et script_complet.txt. Renvoie le nombre de fichiers."""
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    largeur = max(2, len(str(len(projet.scenes))))
    n, complet = 0, []
    for i, s in enumerate(projet.scenes, start=1):
        if not s.narration.strip():
            continue
        nom = f"{i:0{largeur}d}"
        (dossier / f"{nom}.txt").write_text(s.narration.strip() + "\n", encoding="utf-8")
        complet.append(f"[{nom}] {s.narration.strip()}")
        n += 1
    if complet:
        (dossier / "script_complet.txt").write_text("\n\n".join(complet) + "\n", encoding="utf-8")
    return n


def associer_voix(projet: Projet, dossier: str | Path) -> list[tuple[int, str]]:
    """Rattache 01.wav (ou scene_01.mp3, 1-intro.wav…) à la scène 1, etc.

    Le premier nombre du nom de fichier donne le numéro de scène.
    Renvoie [(numéro de scène, fichier)].
    """
    trouves = []
    for f in sorted(Path(dossier).iterdir()):
        if f.suffix.lower() not in EXTENSIONS_AUDIO:
            continue
        m = re.search(r"\d+", f.stem)
        if not m:
            continue
        num = int(m.group())
        if 1 <= num <= len(projet.scenes) and all(n != num for n, _ in trouves):
            s = projet.scenes[num - 1]
            s.audio = str(f.resolve())
            s.caler_sur_audio = True
            trouves.append((num, f.name))
    return trouves


__all__ = ["construire_prompt", "projet_depuis_ia", "exporter_narrations", "associer_voix",
           "resoudre_icone", "extraire_json", "ReponseIllisible", "MODELES"]
