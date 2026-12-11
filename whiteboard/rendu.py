"""Mise en page des scènes et fabrication des images de la vidéo."""
from __future__ import annotations

import math
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import i18n
from .i18n import tr
from .main import charger_main
from .projet import Projet, Scene
from .traits import masque_encre, ordre_cellules
from .vecteur import (_ligne, _reechantillonner, charger_vecteur, est_clipart, est_icone, est_vectoriel,
                      rendre_vecteur)
from .video import EcrivainVideo, PisteAudio, duree_audio

DOSSIER_ASSETS = Path(__file__).parent / "assets"
POLICE_FOURNIE = DOSSIER_ASSETS / "polices" / "PatrickHand-Regular.ttf"

DUREE_ENTREE = 0.35      # la main entre dans l'écran
DUREE_SORTIE = 0.45      # la main sort
DUREE_COULEUR = 0.8      # apparition des couleurs
DUREE_TRANSITION = 0.6
DECALAGE_VOIX = 0.25     # la voix démarre peu après le début de la scène
DUREE_POP = 0.22         # apparition « tampon » d'un élément instantané (modèle accroche)


@dataclass(frozen=True)
class Rythme:
    """Cadence de l'animation. Le rythme « short » supprime les temps morts qui font décrocher sur téléphone."""
    entree: float          # la main arrive sur le premier trait
    sortie: float          # la main quitte l'écran en fin de scène
    couleur: float         # apparition des couleurs
    transition: float      # durée des transitions glisser / fondu
    main_reste: bool       # la main ne sort pas entre deux scènes : elle file au trait suivant
    acceleration: float    # 1 = tracé régulier ; > 1 = rapide au début, le visuel apparaît vite
    zoom_pause: float      # zoom lent pendant la pause finale (0 = image fixe)


RYTHMES: dict[str, Rythme] = {
    "normal": Rythme(DUREE_ENTREE, DUREE_SORTIE, DUREE_COULEUR, DUREE_TRANSITION, False, 1.0, 0.0),
    "short": Rythme(0.12, 0.3, 0.3, 0.25, True, 1.7, 0.035),
}


def rythme(projet: Projet) -> Rythme:
    return RYTHMES.get(projet.rythme, RYTHMES["normal"])


def zone_sure(projet: Projet) -> tuple[int, int]:
    """Largeur et hauteur utiles pour la mise en page.

    En vertical (Shorts), l'interface de YouTube recouvre le bas de l'écran (titre, chaîne) et une colonne
    à droite (j'aime, commentaires, partage) : on n'y place rien. Avec des sous-titres incrustés, une bande
    leur est réservée en plus.
    """
    W, H = projet.largeur, projet.hauteur
    vertical = H > W * 1.15
    if vertical:
        w = int(W * 0.90)
        h = int(H * (0.72 if projet.sous_titres else 0.84))
    else:
        w = W
        h = int(H * (0.90 if projet.sous_titres else 1.0))
    return w, h


class Annule(Exception):
    pass


def couleur(hexa: str) -> tuple[int, int, int]:
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def police(projet: Projet, taille: int) -> ImageFont.FreeTypeFont:
    for chemin in (projet.police, str(POLICE_FOURNIE)):
        if chemin and Path(chemin).exists():
            return ImageFont.truetype(chemin, taille)
    return ImageFont.load_default(size=taille)


# ---------------------------------------------------------------------------
# Mise en page
# ---------------------------------------------------------------------------
@dataclass
class Element:
    """Une zone à dessiner : un texte, une image, un dessin vectoriel ou un trait."""
    x: int
    y: int
    croquis: np.ndarray            # RGB : l'élément dessiné au trait
    couverture: np.ndarray         # bool : pixels recouverts par le trait
    finale: np.ndarray | None      # RGB : version en couleur, ou None
    cellules: list[tuple[int, int]] = field(default_factory=list)
    taille_cellule: int = 8
    points: np.ndarray | None = None   # dessin vectoriel : parcours (x, y, rayon) de la main
    lecture: bool = False              # texte : tracé de gauche à droite
    instant: bool = False              # affiché d'un coup (effet tampon) au lieu d'être dessiné par la main

    @property
    def largeur(self) -> int:
        return self.croquis.shape[1]

    @property
    def hauteur(self) -> int:
        return self.croquis.shape[0]

    def placer(self, x: float | None = None, y: float | None = None,
               cx: float | None = None, cy: float | None = None) -> "Element":
        """Positionne l'élément par son coin (x, y) ou par son centre (cx, cy)."""
        if cx is not None:
            self.x = int(round(cx - self.largeur / 2))
        if x is not None:
            self.x = int(round(x))
        if cy is not None:
            self.y = int(round(cy - self.hauteur / 2))
        if y is not None:
            self.y = int(round(y))
        return self


@dataclass
class ScenePreparee:
    scene: Scene
    elements: list[Element]
    duree_dessin: float
    pause: float
    duree_voix: float = 0.0
    etapes: list[tuple[int, int, int]] = field(default_factory=list)   # (élément, a, b) ou (-1, x, y) déplacement
    defil: "Defilement | None" = None   # scène « texte défilant » : pas de main, le texte défile
    entree: float = DUREE_ENTREE        # durée d'arrivée de la main (dépend du rythme)

    @property
    def duree(self) -> float:
        return self.entree + self.duree_dessin + self.pause


def _couper_lignes(texte: str, fnt: ImageFont.FreeTypeFont, largeur_max: int) -> list[str]:
    lignes: list[str] = []
    for paragraphe in texte.split("\n"):
        mots, courante = paragraphe.split(), ""
        if not mots:
            lignes.append("")
            continue
        for mot in mots:
            essai = (courante + " " + mot).strip()
            if fnt.getlength(essai) <= largeur_max or not courante:
                courante = essai
            else:
                lignes.append(courante)
                courante = mot
        lignes.append(courante)
    return lignes


def _composer(alpha: np.ndarray, fond, encre) -> np.ndarray:
    f = np.array(fond, dtype=np.float32)
    e = np.array(encre, dtype=np.float32)
    a = alpha[..., None]
    return (f * (1 - a) + e * a).astype(np.uint8)


def _recadrer(img: Image.Image, fond: tuple[int, int, int]) -> Image.Image:
    """Retire les marges vides (transparentes ou couleur du fond) autour d'une image."""
    a = np.asarray(img)
    plein = a[..., 3] > 10
    diff = np.abs(a[..., :3].astype(np.int16) - np.array(fond, dtype=np.int16)).max(axis=2) > 18
    utile = plein & diff
    ys, xs = np.nonzero(utile)
    if len(xs) == 0:
        return img
    m = max(4, int(0.02 * max(img.size)))
    return img.crop((max(0, xs.min() - m), max(0, ys.min() - m),
                     min(img.width, xs.max() + m + 1), min(img.height, ys.max() + m + 1)))


class Fabrique:
    """Fabrique les éléments d'une scène (textes, visuels, traits) à la bonne échelle."""

    def __init__(self, projet: Projet, scene: Scene):
        self.p, self.scene = projet, scene
        self.ecran = (projet.largeur, projet.hauteur)
        self.W, self.H = zone_sure(projet)      # zone où l'on met en page (le reste est réservé à l'interface)
        self.R = min(self.ecran)                # référence des tailles (marche aussi en vertical)
        self.mx, self.my = int(self.W * 0.06), int(self.H * 0.06)
        self.fond, self.encre = couleur(projet.fond), couleur(projet.encre)
        self.trait = max(2.0, self.R * 0.0045)  # épaisseur du feutre
        self.vertical = self.ecran[1] > self.ecran[0] * 1.15

    # --- textes ------------------------------------------------------------
    def texte(self, texte: str, taille: float, largeur_max: float, lignes_max: int | None = None,
              aligne: str = "centre", couleur_texte=None, gras: bool = False) -> Element | None:
        """Texte manuscrit. `gras` épaissit le trait (titres d'accroche, lisibles d'un coup d'œil)."""
        texte = texte.strip()
        if not texte:
            return None
        taille = int(taille)
        fnt = police(self.p, taille)
        lignes = _couper_lignes(texte, fnt, int(largeur_max))
        while lignes_max and len(lignes) > lignes_max and taille > 14:
            taille = int(taille * 0.9)
            fnt = police(self.p, taille)
            lignes = _couper_lignes(texte, fnt, int(largeur_max))
        epais = max(1, round(taille / 22)) if gras else 0
        interligne = int(taille * 1.2)
        largeur = max(1, int(max(fnt.getlength(l) for l in lignes)) + 8 + 2 * epais)
        hauteur = interligne * len(lignes) + int(taille * 0.35) + 2 * epais
        alpha = Image.new("L", (largeur, hauteur), 0)
        d = ImageDraw.Draw(alpha)
        for i, l in enumerate(lignes):
            x = 4 + epais if aligne == "gauche" else (largeur - fnt.getlength(l)) / 2
            d.text((x, i * interligne + epais), l, font=fnt, fill=255, stroke_width=epais, stroke_fill=255)
        a = np.asarray(alpha).astype(np.float32) / 255
        return Element(0, 0, _composer(a, self.fond, couleur_texte or self.encre), a > 0.08, None,
                       taille_cellule=max(3, round(taille / 7)), lecture=True)

    # --- images et dessins vectoriels -------------------------------------
    def visuel(self, source: str, largeur_max: float, hauteur_max: float) -> Element | None:
        """Image (PNG, JPG…), fichier SVG ou icône de la bibliothèque (« icone:nom »)."""
        source = (source or "").strip()
        if not source or largeur_max < 8 or hauteur_max < 8:
            return None
        if est_vectoriel(source):
            base = source.split("+")[0].strip()
            if base.lower().endswith(".svg") and not Path(base).exists():
                return None
            try:
                chemins = charger_vecteur(source)
            except Exception:  # noqa: BLE001  (icône inconnue, SVG illisible)
                return None
            r = rendre_vecteur(chemins, int(largeur_max), int(hauteur_max), self.trait * 0.8,
                               self.trait * 2.2, self.fond, self.encre,
                               couleur=self.scene.mode == "couleur")
            if r is None:
                return None
            return Element(0, 0, _composer(r.croquis_alpha, self.fond, self.encre),
                           r.croquis_alpha > 0.03, r.finale, points=r.points)
        if not Path(source).exists():
            return None
        img = _recadrer(Image.open(source).convert("RGBA"), self.fond)
        f = min(largeur_max / img.width, hauteur_max / img.height)
        w, h = max(1, int(img.width * f)), max(1, int(img.height * f))
        img = img.resize((w, h), Image.LANCZOS)
        fond = Image.new("RGBA", (w, h), self.fond + (255,))
        fond.alpha_composite(img)
        rgb = np.asarray(fond.convert("RGB"))
        encre = masque_encre(rgb, self.scene.sensibilite)
        a = cv2.GaussianBlur(encre.astype(np.float32), (0, 0), 0.7)
        finale = rgb.copy() if self.scene.mode == "couleur" else None
        return Element(0, 0, _composer(a, self.fond, self.encre), a > 0.03, finale,
                       taille_cellule=max(5, round(self.R / 90)))

    # --- dessins vectoriels en coordonnées écran (graphiques, bulles…) ------
    def dessin(self, chemins, couleur: bool = True) -> Element | None:
        """Formes déjà placées à l'écran (avec remplissages éventuels), dessinées par la main."""
        chemins = [c for c in chemins if c.sous_chemins]
        if not chemins:
            return None
        ep = max((c.epaisseur for c in chemins), default=self.trait) or self.trait
        r = rendre_vecteur(chemins, 0, 0, self.trait, max(ep, self.trait), self.fond, self.encre,
                           couleur=couleur and self.scene.mode == "couleur", fixe=True)
        if r is None:
            return None
        return Element(int(round(r.origine[0])), int(round(r.origine[1])),
                       _composer(r.croquis_alpha, self.fond, self.encre), r.croquis_alpha > 0.03, r.finale,
                       points=r.points)

    # --- traits à main levée ----------------------------------------------
    def traits(self, polylignes: list, epaisseur: float | None = None, couleur_trait=None) -> Element | None:
        """Traits en coordonnées écran (flèches, soulignés, cercles…) ; `couleur_trait` pour un surligneur."""
        polys = [np.asarray(p, dtype=np.float64) for p in polylignes if len(p) >= 2]
        if not polys:
            return None
        ep = epaisseur or self.trait
        marge = ep + 2
        tous = np.concatenate(polys)
        ox, oy = math.floor(tous[:, 0].min() - marge), math.floor(tous[:, 1].min() - marge)
        w = int(math.ceil(tous[:, 0].max() + marge)) - ox + 1
        h = int(math.ceil(tous[:, 1].max() + marge)) - oy + 1
        k = 2
        alpha = Image.new("L", (w * k, h * k), 0)
        d = ImageDraw.Draw(alpha)
        points = []
        r = ep / 2 + 1.5
        for p in polys:
            loc = p - (ox, oy)
            _ligne(d, loc * k, ep * k, 255)
            for q in _reechantillonner(loc, max(1.2, r * 0.7)):
                points.append((q[0], q[1], r))
        a = np.asarray(alpha.resize((w, h), Image.LANCZOS)).astype(np.float32) / 255
        return Element(ox, oy, _composer(a, self.fond, couleur_trait or self.encre), a > 0.03, None,
                       points=np.array(points, dtype=np.float32).reshape(-1, 3))


def _rogner(el: Element, W: int, H: int) -> Element | None:
    """Garde seulement la partie d'un élément qui tient dans l'écran."""
    x0, y0 = max(0, -el.x), max(0, -el.y)
    x1 = min(el.largeur, W - el.x)
    y1 = min(el.hauteur, H - el.y)
    if x1 <= x0 or y1 <= y0:
        return None
    if (x0, y0, x1, y1) == (0, 0, el.largeur, el.hauteur):
        return el
    pts = None
    if el.points is not None:
        pts = el.points.copy()
        pts[:, 0] -= x0
        pts[:, 1] -= y0
        garde = (pts[:, 0] >= 0) & (pts[:, 1] >= 0) & (pts[:, 0] < x1 - x0) & (pts[:, 1] < y1 - y0)
        pts = pts[garde]
    return Element(el.x + x0, el.y + y0, el.croquis[y0:y1, x0:x1], el.couverture[y0:y1, x0:x1],
                   None if el.finale is None else el.finale[y0:y1, x0:x1], [], el.taille_cellule,
                   pts, el.lecture, el.instant)


def preparer_scene(projet: Projet, scene: Scene) -> ScenePreparee:
    """Met en page une scène, sous la langue du projet : les textes que la mise en page ajoute (actions de fin
    de vidéo, valeurs, titres de repli…) suivent projet.langue, jamais la langue de l'interface."""
    with i18n.langue_contenu(projet.langue):
        from .modeles import construire

        W, H = projet.largeur, projet.hauteur
        fab = Fabrique(projet, scene)
        if scene.defilement:
            return _preparer_defilement(projet, scene, fab)
        elements = [e for e in construire(fab, scene) if e is not None]
        elements = [e for e in (_rogner(e, W, H) for e in elements) if e is not None]

        # Ordre de tracé, élément par élément, en partant de la position de la main
        pas_saut = max(8.0, fab.R / 45)  # longueur d'un pas quand la main se déplace sans dessiner
        main_pos = (W * 0.75, H * 1.0)
        etapes: list[tuple[int, int, int]] = []
        precedent = None

        def deplacer_vers(cx, cy, seuil):
            if precedent is None:
                return
            dist = math.hypot(cx - precedent[0], cy - precedent[1])
            if dist > seuil:
                n = int(dist / pas_saut)
                for k in range(1, n + 1):
                    f = k / (n + 1)
                    etapes.append((-1, int(precedent[0] + (cx - precedent[0]) * f),
                                   int(precedent[1] + (cy - precedent[1]) * f)))

        for i, el in enumerate(elements):
            if el.instant:  # affiché d'un coup : la main ne le trace pas
                continue
            if el.points is not None:
                for k, (px, py, r) in enumerate(el.points):
                    cx, cy = el.x + float(px), el.y + float(py)
                    deplacer_vers(cx, cy, max(4 * r, pas_saut))
                    etapes.append((i, k, 0))
                    precedent = (cx, cy)
            else:
                depart = (main_pos[0] - el.x, main_pos[1] - el.y)
                el.cellules = ordre_cellules(el.couverture, el.taille_cellule, depart, lecture=el.lecture)
                for (r, c) in el.cellules:
                    cx = el.x + (c + 0.5) * el.taille_cellule
                    cy = el.y + (r + 0.5) * el.taille_cellule
                    deplacer_vers(cx, cy, el.taille_cellule * 6)
                    etapes.append((i, r, c))
                    precedent = (cx, cy)
            if precedent is not None:
                main_pos = precedent

        # Durées
        ry = rythme(projet)
        duree_dessin, pause, d_voix = scene.duree_dessin, scene.pause, 0.0
        a_couleur = any(e.finale is not None for e in elements)
        pause_min = ry.sortie + (ry.couleur if a_couleur else 0) + (0.15 if ry.main_reste else 0.3)
        if ry.main_reste:
            pause = min(pause, max(pause_min, 1.0))   # rythme short : jamais plus d'une seconde d'arrêt sur image
        if scene.audio and Path(scene.audio).exists():
            d_voix = duree_audio(scene.audio)
            if scene.caler_sur_audio:
                total = DECALAGE_VOIX + d_voix + (0.3 if ry.main_reste else 0.5)
                pause = max(pause_min, min(pause, total * 0.4))
                duree_dessin = max(1.0 if ry.main_reste else 1.5, total - ry.entree - pause)
        pause = max(pause, pause_min)
        if not etapes:
            duree_dessin = 0.0
        return ScenePreparee(scene, elements, max(0.0, duree_dessin), pause, d_voix, etapes, entree=ry.entree)


# ---------------------------------------------------------------------------
# Texte défilant
# ---------------------------------------------------------------------------
@dataclass
class Defilement:
    """Texte qui défile de bas en haut pendant la lecture : on le lit de haut en bas."""
    texte: np.ndarray        # alpha (h, w) du bloc de texte
    x: int                   # position horizontale du bloc
    zone: tuple[int, int]    # bande verticale où le texte est visible (haut, bas)
    y_debut: float           # position du haut du bloc au début du défilement
    y_fin: float             # … et à la fin
    t_debut: float           # instants (s, depuis le début de la scène) du défilement
    t_fin: float
    titre: np.ndarray | None = None   # alpha du titre, fixe en haut de l'écran
    titre_xy: tuple[int, int] = (0, 0)


FONDU_DEFIL = 0.5        # apparition du texte
BORD_DEFIL = 0.14        # part de la zone où le texte s'estompe, en haut et en bas


def _texte_defilant(scene: Scene) -> str:
    """Le texte de la scène, sans les visuels « [icone] » de début de ligne ; à défaut la narration."""
    texte = scene.texte.strip() or scene.narration.strip()
    lignes = [re.sub(r"^\s*\[[^\]]*\]\s*", "", l) for l in texte.replace("\r\n", "\n").split("\n")]
    return "\n".join(lignes).strip()


def _bloc_texte(projet: Projet, texte: str, taille: int, largeur_max: int) -> tuple[np.ndarray, int]:
    fnt = police(projet, taille)
    lignes = _couper_lignes(texte, fnt, largeur_max)
    interligne = int(taille * 1.4)
    largeur = max(1, int(max(fnt.getlength(l) for l in lignes)) + 8)
    hauteur = interligne * len(lignes) + int(taille * 0.4)
    alpha = Image.new("L", (largeur, hauteur), 0)
    d = ImageDraw.Draw(alpha)
    for i, l in enumerate(lignes):
        d.text(((largeur - fnt.getlength(l)) / 2, i * interligne), l, font=fnt, fill=255)
    return np.asarray(alpha).astype(np.float32) / 255, interligne


def _preparer_defilement(projet: Projet, scene: Scene, fab: Fabrique) -> ScenePreparee:
    with i18n.langue_contenu(projet.langue):
        W, H, R = fab.W, fab.H, fab.R
        haut = fab.my
        titre, titre_xy = None, (0, 0)
        if scene.titre.strip():
            el = fab.texte(scene.titre, R * (0.085 if fab.vertical else 0.075), W - 2 * fab.mx, lignes_max=2)
            if el is not None:
                a = np.abs(el.croquis.astype(np.float32) - np.array(fab.fond, np.float32)).max(axis=2)
                ecart = max(1.0, float(np.abs(np.array(fab.encre, np.float32) - np.array(fab.fond, np.float32)).max()))
                titre = np.clip(a / ecart, 0, 1)
                titre_xy = (int((W - el.largeur) / 2), haut)
                haut += el.hauteur + int(R * 0.03)
        zone = (haut, H - fab.my)

        texte = _texte_defilant(scene)
        taille = int(R * (0.062 if fab.vertical else 0.058))
        largeur_max = int(W * (0.86 if fab.vertical else 0.7))
        if texte:
            bloc, interligne = _bloc_texte(projet, texte, taille, largeur_max)
        else:
            bloc, interligne = np.zeros((1, 1), np.float32), taille
        # Ligne de lecture : la ligne lue se trouve au tiers haut de la zone.
        lecture = zone[0] + (zone[1] - zone[0]) * 0.3
        premiere = interligne * 0.55
        derniere = bloc.shape[0] - interligne * 0.85
        y_debut = lecture - premiere
        y_fin = min(y_debut, lecture - derniere)

        # Durées : sur la voix off si elle existe, sinon durée du dessin + pause.
        d_voix = 0.0
        if scene.audio and Path(scene.audio).exists():
            d_voix = duree_audio(scene.audio)
        if d_voix and scene.caler_sur_audio:
            total = DECALAGE_VOIX + d_voix + 0.8
        else:
            total = scene.duree_dessin + scene.pause
        total = max(2.0, total)
        if d_voix:
            t_debut, t_fin = DECALAGE_VOIX + 0.2, min(total - 0.3, DECALAGE_VOIX + d_voix)
        else:
            t_debut, t_fin = FONDU_DEFIL + 0.3, total - 0.6
        t_fin = max(t_debut + 0.1, t_fin)
        pause = 0.5
        entree = rythme(projet).entree
        defil = Defilement(bloc, int((W - bloc.shape[1]) / 2), zone, y_debut, y_fin, t_debut, t_fin, titre, titre_xy)
        return ScenePreparee(scene, [], max(0.0, total - entree - pause), pause, d_voix, [], defil, entree=entree)


def image_defilement(projet: Projet, df: Defilement, t: float) -> np.ndarray:
    """L'image de la scène « texte défilant » à l'instant t (secondes depuis le début de la scène)."""
    W, H = projet.largeur, projet.hauteur
    alpha = np.zeros((H, W), np.float32)
    if t <= df.t_debut:
        y = df.y_debut
    elif t >= df.t_fin:
        y = df.y_fin
    else:
        y = df.y_debut + (df.y_fin - df.y_debut) * (t - df.t_debut) / (df.t_fin - df.t_debut)
    # Décalage au sous-pixel près : mélange de deux positions entières voisines.
    yi = math.floor(y)
    f = y - yi
    h, w = df.texte.shape
    z0, z1 = df.zone
    bloc = df.texte
    if f > 1e-3:
        decale = np.zeros((h + 1, w), np.float32)
        decale[:h] += bloc * (1 - f)
        decale[1:] += bloc * f
        bloc, h = decale, h + 1
    a0, a1 = max(z0, yi), min(z1, yi + h)
    x0, x1 = max(0, df.x), min(W, df.x + w)
    if a1 > a0 and x1 > x0:
        alpha[a0:a1, x0:x1] = bloc[a0 - yi:a1 - yi, x0 - df.x:x1 - df.x]
        # Fondu en haut et en bas de la zone
        bord = max(1, int((z1 - z0) * BORD_DEFIL))
        ys = np.arange(a0, a1, dtype=np.float32)
        m = np.clip(np.minimum((ys - z0) / bord, (z1 - ys) / (bord * 1.3)), 0, 1)
        alpha[a0:a1] *= (m * m * (3 - 2 * m))[:, None]
    alpha *= _lisse(t / FONDU_DEFIL)
    if df.titre is not None:
        tx, ty = df.titre_xy
        th, tw = df.titre.shape
        zone_t = alpha[ty:ty + th, tx:tx + tw]
        np.maximum(zone_t, df.titre[:zone_t.shape[0], :zone_t.shape[1]] * _lisse(t / FONDU_DEFIL), out=zone_t)
    return _composer(alpha, couleur(projet.fond), couleur(projet.encre))


# ---------------------------------------------------------------------------
# Animation
# ---------------------------------------------------------------------------
class Animateur:
    def __init__(self, projet: Projet):
        self.p = projet
        self.ry = rythme(projet)
        self.fond = np.empty((projet.hauteur, projet.largeur, 3), dtype=np.uint8)
        self.fond[:] = couleur(projet.fond)
        main, pointe = charger_main(projet.main, projet.pointe_main, min(projet.largeur, projet.hauteur),
                                    max(projet.largeur, projet.hauteur))
        self.main_rgb = main[..., :3].astype(np.float32)
        self.main_a = main[..., 3:].astype(np.float32) / 255
        self.pointe = pointe
        self.hors_ecran = (projet.largeur * 0.85, projet.hauteur * 1.35)
        self.main_pos: tuple[float, float] = self.hors_ecran   # où se trouve la pointe entre deux scènes
        # Journal de l'animation : vitesse de la pointe à chaque image (px) et événements (image, genre).
        self.vitesses: list[float] = []
        self.evenements: list[tuple[int, str]] = []

    def poser_main(self, image: np.ndarray, x: float, y: float) -> None:
        """Dessine la main avec la pointe du feutre en (x, y)."""
        H, W = image.shape[:2]
        mh, mw = self.main_a.shape[:2]
        ox, oy = int(round(x - self.pointe[0])), int(round(y - self.pointe[1]))
        x0, y0, x1, y1 = max(0, ox), max(0, oy), min(W, ox + mw), min(H, oy + mh)
        if x0 >= x1 or y0 >= y1:
            return
        sx0, sy0 = x0 - ox, y0 - oy
        a = self.main_a[sy0:sy0 + (y1 - y0), sx0:sx0 + (x1 - x0)]
        m = self.main_rgb[sy0:sy0 + (y1 - y0), sx0:sx0 + (x1 - x0)]
        zone = image[y0:y1, x0:x1].astype(np.float32)
        image[y0:y1, x0:x1] = (m * a + zone * (1 - a)).astype(np.uint8)

    def _zoom(self, img: np.ndarray, k: float) -> np.ndarray:
        """Zoom avant léger centré (effet « Ken Burns ») : l'image reste vivante pendant la pause."""
        if k <= 1.0005:
            return img
        H, W = img.shape[:2]
        w, h = int(round(W / k)), int(round(H / k))
        x0, y0 = (W - w) // 2, (H - h) // 2
        return cv2.resize(img[y0:y0 + h, x0:x0 + w], (W, H), interpolation=cv2.INTER_LINEAR)

    @staticmethod
    def _coller_instant(img: np.ndarray, el: Element, echelle: float = 1.0) -> None:
        """Pose un élément instantané, éventuellement agrandi autour de son centre (effet tampon)."""
        H, W = img.shape[:2]
        if abs(echelle - 1.0) < 1e-3:
            x0, y0 = el.x, el.y
            croquis, couv = el.croquis, el.couverture
        else:
            w, h = max(1, int(round(el.largeur * echelle))), max(1, int(round(el.hauteur * echelle)))
            croquis = cv2.resize(el.croquis, (w, h), interpolation=cv2.INTER_LINEAR)
            couv = cv2.resize(el.couverture.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0
            x0, y0 = int(round(el.x + el.largeur / 2 - w / 2)), int(round(el.y + el.hauteur / 2 - h / 2))
        h, w = croquis.shape[:2]
        ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        if ax1 <= ax0 or ay1 <= ay0:
            return
        sx, sy = ax0 - x0, ay0 - y0
        zone = img[ay0:ay1, ax0:ax1]
        m = couv[sy:sy + (ay1 - ay0), sx:sx + (ax1 - ax0)]
        zone[m] = croquis[sy:sy + (ay1 - ay0), sx:sx + (ax1 - ax0)][m]

    def _journal(self, vitesse: float, evenement: str | None = None) -> None:
        if evenement:
            self.evenements.append((len(self.vitesses), evenement))
        self.vitesses.append(float(vitesse))

    def images_scene(self, sp: ScenePreparee, derniere: bool = True) -> Iterator[np.ndarray]:
        p, fps, ry = self.p, self.p.fps, self.ry
        if sp.defil is not None:
            n = int(round(sp.entree * fps)) + int(round(sp.duree_dessin * fps)) + int(round(sp.pause * fps))
            self.main_pos = self.hors_ecran
            for f in range(n):
                self._journal(0.0)
                yield image_defilement(p, sp.defil, f / fps)
            return
        toile = self.fond.copy()
        n_entree = int(round(sp.entree * fps))
        n_dessin = int(round(sp.duree_dessin * fps))
        n_pause = int(round(sp.pause * fps))
        n_sortie = int(round(ry.sortie * fps))
        n_couleur = int(round(ry.couleur * fps))
        n_pop = max(1, int(round(DUREE_POP * fps)))
        etapes = sp.etapes
        instants = [el for el in sp.elements if el.instant]

        def centre(etape):
            i, a, b = etape
            if i < 0:
                return float(a), float(b)
            el = sp.elements[i]
            if el.points is not None:
                return el.x + float(el.points[a, 0]), el.y + float(el.points[a, 1])
            return el.x + (b + 0.5) * el.taille_cellule, el.y + (a + 0.5) * el.taille_cellule

        def reveler(etape):
            i, r, c = etape
            if i < 0:
                return
            el = sp.elements[i]
            if el.points is not None:
                # dessin vectoriel : on révèle un petit disque autour de la pointe
                px, py, rayon = (float(v) for v in el.points[r])
                ri = int(math.ceil(rayon)) + 1
                xs0, ys0 = max(0, int(px) - ri), max(0, int(py) - ri)
                xs1, ys1 = min(el.largeur, int(px) + ri + 1), min(el.hauteur, int(py) + ri + 1)
                if xs1 <= xs0 or ys1 <= ys0:
                    return
                yy, xx = np.ogrid[ys0:ys1, xs0:xs1]
                m = ((xx - px) ** 2 + (yy - py) ** 2 <= rayon * rayon) & el.couverture[ys0:ys1, xs0:xs1]
                cible = toile[el.y + ys0:el.y + ys1, el.x + xs0:el.x + xs1]
                cible[m] = el.croquis[ys0:ys1, xs0:xs1][m]
                return
            t = el.taille_cellule
            ys, xs = r * t, c * t
            ye, xe = min(ys + t, el.croquis.shape[0]), min(xs + t, el.croquis.shape[1])
            cov = el.couverture[ys:ye, xs:xe]
            cible = toile[el.y + ys:el.y + ye, el.x + xs:el.x + xe]
            cible[cov] = el.croquis[ys:ye, xs:xe][cov]

        poses = [False]

        def image_avec_instants(base: np.ndarray, f_global: int) -> np.ndarray:
            """Copie de la toile, avec les éléments instantanés : effet tampon (agrandis puis à leur taille)
            sur les premières images, puis posés définitivement sur la toile."""
            if f_global >= n_pop and not poses[0]:
                for el in instants:
                    self._coller_instant(base, el)
                poses[0] = True
            img = base.copy()
            if f_global < n_pop:
                k = _lisse((f_global + 1) / n_pop)
                echelle = 1.0 + 0.35 * (1 - k)
                for el in instants:
                    self._coller_instant(img, el, echelle)
            return img

        premier = centre(etapes[0]) if etapes else (self.main_pos if ry.main_reste else self.hors_ecran)
        depart = self.main_pos if (ry.main_reste and self.main_pos != self.hors_ecran) else self.hors_ecran
        f_global = 0
        if instants:
            self.evenements.append((len(self.vitesses), "tampon"))

        # 1. la main arrive sur le premier trait (de l'extérieur, ou de là où elle était)
        mx, my = depart
        for f in range(n_entree):
            k = _lisse((f + 1) / max(1, n_entree))
            nx, ny = depart[0] + (premier[0] - depart[0]) * k, depart[1] + (premier[1] - depart[1]) * k
            self._journal(0.0)
            mx, my = nx, ny
            img = image_avec_instants(toile, f_global)
            self.poser_main(img, mx, my)
            f_global += 1
            yield img
        if not n_entree:
            mx, my = premier

        # 2. le dessin
        fait = 0
        for f in range(n_dessin):
            if f == n_dessin - 1:
                cible_n = len(etapes)
            else:
                t = (f + 1) / n_dessin
                part = 1 - (1 - t) ** ry.acceleration   # rythme short : rapide au début
                cible_n = int(len(etapes) * part)
            while fait < cible_n:
                reveler(etapes[fait])
                fait += 1
            ax, ay = mx, my
            if fait:
                tx, ty = centre(etapes[fait - 1])
                mx, my = mx + (tx - mx) * 0.6, my + (ty - my) * 0.6
            self._journal(math.hypot(mx - ax, my - ay))
            temps = f / fps
            img = image_avec_instants(toile, f_global)
            self.poser_main(img, mx + 1.5 * math.sin(temps * 17), my + 1.5 * math.cos(temps * 13))
            f_global += 1
            yield img
        while fait < len(etapes):  # sécurité (durée nulle)
            reveler(etapes[fait])
            fait += 1
        # Les aplats foncés des dessins vectoriels ne sont révélés qu'autour de leur contour :
        # on complète le croquis à la fin du tracé.
        for el in sp.elements:
            if el.points is not None and not el.instant:
                zone = toile[el.y:el.y + el.hauteur, el.x:el.x + el.largeur]
                zone[el.couverture] = el.croquis[el.couverture]
        if not poses[0]:
            for el in instants:
                self._coller_instant(toile, el)

        # 3. les couleurs apparaissent, la main sort (ou reste prête pour la scène suivante), pause
        trait = toile.copy()
        couleur_finale = trait.copy()
        for el in sp.elements:
            _coller_finale(couleur_finale, el, self.fond[0, 0])
        a_couleur = any(el.finale is not None for el in sp.elements)
        main_sort = derniere or not ry.main_reste
        if a_couleur:
            self.evenements.append((len(self.vitesses), "couleur"))
        for f in range(n_pause):
            if a_couleur and f < n_couleur:
                k = _lisse((f + 1) / n_couleur)
                img = (trait.astype(np.float32) * (1 - k) + couleur_finale.astype(np.float32) * k).astype(np.uint8)
            else:
                img = (couleur_finale if a_couleur else trait).copy()
            if main_sort:
                if f < n_sortie:
                    k = _lisse((f + 1) / max(1, n_sortie))
                    self.poser_main(img, mx + (self.hors_ecran[0] - mx) * k, my + (self.hors_ecran[1] - my) * k)
            else:
                temps = f / fps
                self.poser_main(img, mx + 1.2 * math.sin(temps * 5), my + 1.2 * math.cos(temps * 4))
            self._journal(0.0)
            if ry.zoom_pause > 0 and n_pause > 1:
                img = self._zoom(img, 1.0 + ry.zoom_pause * _lisse(f / (n_pause - 1)))
            yield img
        self.main_pos = self.hors_ecran if main_sort else (mx, my)

    def transition(self, avant: np.ndarray, apres: np.ndarray) -> Iterator[np.ndarray]:
        n = int(round(self.ry.transition * self.p.fps))
        mode = self.p.transition
        if mode == "coupe" or n == 0:
            return
        W = self.p.largeur
        for f in range(n):
            k = _lisse((f + 1) / n)
            if mode == "glisser":
                dx = int(round(W * k))
                img = np.empty_like(avant)
                img[:, :W - dx] = avant[:, dx:]
                img[:, W - dx:] = apres[:, :dx]
            else:  # fondu
                img = (avant.astype(np.float32) * (1 - k) + apres.astype(np.float32) * k).astype(np.uint8)
            self._journal(0.0)
            yield img


def _lisse(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def minutage(projet: Projet, preparees: list[ScenePreparee]) -> tuple[list[int], int, float]:
    """Nombre d'images par scène, nombre d'images de transition et durée totale (s)."""
    ry = rythme(projet)
    trans = 0 if projet.transition == "coupe" else int(round(ry.transition * projet.fps))
    n_scenes = [int(round(sp.entree * projet.fps)) + int(round(sp.duree_dessin * projet.fps))
                + int(round(sp.pause * projet.fps)) for sp in preparees]
    total = sum(n_scenes) + trans * (len(preparees) - 1)
    return n_scenes, trans, total / projet.fps


def _groupes_sous_titres(projet: Projet, sp: ScenePreparee):
    """Groupes de mots minutés de la narration d'une scène (vide si pas de sous-titres)."""
    from .ia import MOTS_PAR_SECONDE
    from .sous_titres import decouper

    if not projet.sous_titres or sp.defil is not None or not sp.scene.narration.strip():
        return []
    if sp.duree_voix > 0:
        debut, duree = DECALAGE_VOIX, sp.duree_voix
    else:
        # Sans voix off : au rythme d'une lecture posée, mais en occupant la scène (les mots restent lisibles
        # jusqu'au bout plutôt que de disparaître avant la fin du dessin).
        mots = len(sp.scene.narration.split())
        disponible = max(0.5, sp.duree - DECALAGE_VOIX - 0.3)
        debut, duree = DECALAGE_VOIX, min(disponible, max(1.0, mots / MOTS_PAR_SECONDE, disponible * 0.8))
    return decouper(sp.scene.narration, debut, max(0.5, duree), projet.sous_titres)


def exporter(projet: Projet, sortie: str, progression: Callable[[float, str], None] | None = None,
             arret: threading.Event | None = None, echelle: float = 1.0,
             indices: list[int] | None = None, fichiers_annexes: bool | None = None) -> str:
    """Fabrique la vidéo. `echelle` < 1 donne un aperçu rapide en basse définition.

    Avec `fichiers_annexes` (par défaut : pour un export complet en pleine définition), écrit aussi à côté
    du MP4 les sous-titres (.srt) et la fiche de publication (titres, description, chapitres…).
    """
    ui = i18n.langue_courante()      # langue de l'interface : celle des libellés de progression et des erreurs
    with i18n.langue_contenu(projet.langue):   # le contenu (sous-titres, annexes) suit, lui, la langue du projet
        from copy import deepcopy

        p = deepcopy(projet)
        if echelle != 1.0:
            p.largeur = int(p.largeur * echelle) // 2 * 2
            p.hauteur = int(p.hauteur * echelle) // 2 * 2
            p.fps = max(12, int(p.fps * min(1.0, echelle * 1.3)))
        scenes = [p.scenes[i] for i in indices] if indices is not None else p.scenes
        if not scenes:
            raise ValueError(tr("The project contains no scenes.", ui))
        if fichiers_annexes is None:
            fichiers_annexes = echelle == 1.0 and indices is None

        def signaler(f, msg):
            if progression:
                progression(f, msg)
            if arret is not None and arret.is_set():
                raise Annule()

        preparees = []
        for i, sc in enumerate(scenes):
            signaler(0.0, tr("Preparing scene {i}/{n}…", ui, i=i + 1, n=len(scenes)))
            preparees.append(preparer_scene(p, sc))

        anim = Animateur(p)
        n_scenes, trans, duree = minutage(p, preparees)
        total = sum(n_scenes) + trans * (len(preparees) - 1)

        voix, t, debuts = [], 0.0, []
        for sp, n in zip(preparees, n_scenes):
            debuts.append(t)
            if sp.scene.audio and Path(sp.scene.audio).exists():
                voix.append(PisteAudio(sp.scene.audio, t + DECALAGE_VOIX))
            t += (n + trans) / p.fps
        musique = p.musique if p.musique and Path(p.musique).exists() else ""

        sous_titres = None
        groupes = [_groupes_sous_titres(p, sp) for sp in preparees]
        if p.sous_titres and any(groupes):
            from .sous_titres import RenduSousTitres
            sous_titres = RenduSousTitres(p)

        Path(sortie).parent.mkdir(parents=True, exist_ok=True)
        ecrivain = EcrivainVideo(sortie, p.largeur, p.hauteur, p.fps, duree, voix, musique, p.volume_musique,
                                 ducking=p.ducking, normaliser=p.normaliser)
        fait, derniere = 0, None
        try:
            for i, sp in enumerate(preparees):
                if derniere is not None:
                    for img in anim.transition(derniere, anim.fond):
                        ecrivain.ecrire(img)
                        fait += 1
                f_scene = 0
                for img in anim.images_scene(sp, derniere=(i == len(preparees) - 1)):
                    if sous_titres is not None and groupes[i]:
                        img = sous_titres.appliquer(img, groupes[i], f_scene / p.fps, i)
                    ecrivain.ecrire(img)
                    derniere = img
                    fait += 1
                    f_scene += 1
                    if fait % 5 == 0:
                        signaler(fait / total, tr("Scene {i}/{n} — frame {done}/{total}", ui, i=i + 1, n=len(preparees),
                                                  done=fait, total=total))
            while fait < total:  # arrondis : on complète avec la dernière image
                ecrivain.ecrire(derniere)
                fait += 1
        except BaseException:
            ecrivain.annuler()
            raise
        signaler(1.0, tr("Finalizing the video…", ui))
        ecrivain.fermer()
        if fichiers_annexes:
            from .publication import ecrire_annexes
            ecrire_annexes(p, sortie, preparees, debuts, groupes)
        if progression:
            progression(1.0, tr("Done", ui))
        return sortie


def image_finale(projet: Projet, scene: Scene, largeur: int = 960) -> Image.Image:
    """Aperçu fixe : la scène une fois terminée."""
    with i18n.langue_contenu(projet.langue):
        from copy import deepcopy

        p = deepcopy(projet)
        f = largeur / p.largeur
        p.largeur, p.hauteur = largeur, int(p.hauteur * f)
        sp = preparer_scene(p, scene)
        if sp.defil is not None:  # début de la lecture : le texte vient d'apparaître
            return Image.fromarray(image_defilement(p, sp.defil, sp.defil.t_debut))
        toile = np.empty((p.hauteur, p.largeur, 3), dtype=np.uint8)
        toile[:] = couleur(p.fond)
        for el in sp.elements:
            if el.finale is not None:
                _coller_finale(toile, el, toile[0, 0].copy())
            else:
                zone = toile[el.y:el.y + el.hauteur, el.x:el.x + el.largeur]
                zone[el.couverture] = el.croquis[el.couverture]
        return Image.fromarray(toile)


def _coller_finale(toile: np.ndarray, el: Element, fond) -> None:
    """Pose la version en couleur d'un élément sans effacer ses voisins."""
    if el.finale is None:
        return
    zone = toile[el.y:el.y + el.hauteur, el.x:el.x + el.largeur]
    utile = (np.abs(el.finale.astype(np.int16) - np.asarray(fond, dtype=np.int16)).max(axis=2) > 6) | el.couverture
    zone[utile] = el.finale[utile]
