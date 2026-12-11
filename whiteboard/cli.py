"""Ligne de commande.

    python -m whiteboard                       → ouvre l'interface
    python -m whiteboard rendu projet.json     → fabrique la vidéo
    python -m whiteboard demo [dossier]        → crée le projet de démonstration
    python -m whiteboard plan plan.txt         → crée un projet à partir d'un plan texte
    python -m whiteboard prompt texte.txt      → prépare le prompt pour une IA
    python -m whiteboard ia reponse.txt        → crée le projet à partir de la réponse de l'IA
    python -m whiteboard narrations projet.json dossier   → 01.txt, 02.txt… pour la synthèse vocale
    python -m whiteboard voix projet.json dossier         → rattache 01.wav, 02.wav… aux scènes
    python -m whiteboard ollama texte.txt      → texte → projet, rédigé par le modèle local Ollama
    python -m whiteboard claude texte.txt      → texte → projet, rédigé par Claude (abonnement, sans API)
    python -m whiteboard tts projet.json       → génère les voix off avec Qwen3-TTS
    python -m whiteboard illustrations projet.json   → prompts d'images pour ChatGPT (lots de 10)
    python -m whiteboard images projet.json lot1.zip lot2.zip  → rattache les images aux scènes
    python -m whiteboard dessiner projet.json  → illustrations dessinées par ChatGPT (Codex, abonnement)
    python -m whiteboard dessiner projet.json --moteur comfyui  → … ou par ComfyUI, en local
    python -m whiteboard comfyui installer     → installe ComfyUI et télécharge ses modèles (images, vidéo)
    python -m whiteboard comfyui verifier      → ComfyUI et ses modèles sont-ils en place ?
    python -m whiteboard auto texte.txt        → tout automatique : scénario, illustrations, voix off, vidéo
    python -m whiteboard verifier-ia           → Claude Code et Codex sont-ils installés et connectés ?
    python -m whiteboard <sous-commande> … --lang es   → … dans la langue demandée (en, fr, es) : aide comprise
    Les sous-commandes et options ont aussi un nom anglais, alias du français (render, import, draw, check-ai… ;
    --output, --preview, --duration…) : les deux syntaxes font le même travail.
(Ollama, Claude, Codex, ComfyUI et Qwen3-TTS utilisent les réglages enregistrés depuis l'interface.)
"""
from __future__ import annotations

import argparse
import inspect
import sys
import time
from pathlib import Path

from .config import Reglages
from .i18n import LANGUES, definir_langue, langue_courante, resoudre_langue, tr, tr_n


def _barre(f: float, msg: str) -> None:
    n = int(f * 30)
    sys.stdout.write(f"\r[{'#' * n}{'.' * (30 - n)}] {f * 100:5.1f} %  {msg[:60]:<60}")
    sys.stdout.flush()


# Valeurs anglaises d'un choix, ramenées à la valeur française que lit le code.
ALIAS_ACTIONS_COMFYUI = {"install": "installer", "check": "verifier", "try": "essai"}
ALIAS_OUTILS = {"all": "tous"}


def _langue_demandee(argv: list[str]) -> str | None:
    """`--lang X` ou `--lang=X` tel qu'écrit dans argv, sans l'analyser : la langue doit être connue avant
    que l'aide ne soit rédigée. None si l'option est absente (ou écrit en dernier, sans valeur). Répétée :
    la dernière, comme argparse (qui garde aussi la dernière valeur)."""
    for k, arg in reversed(list(enumerate(argv))):
        if arg == "--lang" and k + 1 < len(argv):
            return argv[k + 1]
        if arg.startswith("--lang="):
            return arg.partition("=")[2]
    return None


def _lancer(chemin: str | None = None, langue: str | None = None) -> None:
    """Ouvre l'interface, dans `langue` (celle de --lang) quand lancer() sait la recevoir — sinon comme avant."""
    from .gui import lancer
    if langue and "langue" in inspect.signature(lancer).parameters:
        lancer(chemin, langue=langue)
    else:
        lancer(chemin)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    # La langue d'abord — celle de --lang, sinon des réglages, sinon du système — : les analyseurs sont
    # rédigés dans cette langue, pour que « --help » et les messages d'erreur soient traduits.
    definir_langue(resoudre_langue(_langue_demandee(argv) or Reglages.charger().langue))
    if argv and argv[0].lower().endswith(".json"):  # double-clic sur un projet
        _lancer(argv[0], langue=_langue_demandee(argv))
        return 0
    commun = argparse.ArgumentParser(add_help=False)
    commun.add_argument("--lang", choices=sorted(LANGUES), default=argparse.SUPPRESS,
                        help=tr("interface language (default: the Settings language, else the system language)"))
    ap = argparse.ArgumentParser(prog="whiteboard", description=tr("“Hand that draws” videos."),
                                 parents=[commun])
    sous = ap.add_subparsers(dest="commande")

    def sous_commande(nom: str, alias: str = "", **aide) -> argparse.ArgumentParser:
        """Ajoute une sous-commande, avec son nom anglais (`alias`) quand il diffère du français : l'aide d'argparse
        montre les deux. `args.commande` reçoit toujours le nom français, alias compris — le code ci-dessous ne
        lit que lui."""
        parser = sous.add_parser(nom, aliases=[alias] if alias else [], parents=[commun], **aide)
        parser.set_defaults(commande=nom)
        return parser

    r = sous_commande("rendu", "render", help=tr("render a project's video"))
    r.add_argument("projet")
    r.add_argument("-o", "--sortie", "--output", help=tr("MP4 file (default: next to the project)"))
    r.add_argument("--apercu", "--preview", action="store_true", help=tr("quick low-definition render"))
    r.add_argument("--scenes", help=tr("numbers of the scenes to render, e.g. 1,3"))
    r.add_argument("--sans-annexes", "--no-extras", action="store_true",
                   help=tr("do not write the .srt or the publication sheet"))
    r.add_argument("--miniature", "--thumbnail", action="store_true",
                   help=tr("also write the thumbnail (PNG) next to the video"))

    dm = sous_commande("demo", help=tr("create the demonstration project"))
    dm.add_argument("dossier", nargs="?", default="demo")

    pl = sous_commande("plan", "outline", help=tr("create a project from a text outline (# Title / text)"))
    pl.add_argument("fichier")
    pl.add_argument("-o", "--sortie", "--output", help=tr("JSON project to create"))

    pr = sous_commande("prompt", help=tr("prepare the “text → video” prompt for an AI"))
    pr.add_argument("texte", help=tr("source text file"))
    pr.add_argument("--duree", "--duration", type=float, default=3,
                    help=tr("target length in minutes (default 3)"))
    pr.add_argument("--ton", "--tone", default="", help=tr("target audience and tone"))
    pr.add_argument("--short", action="store_true", help=tr("YouTube Short: vertical, under a minute"))
    pr.add_argument("-o", "--sortie", "--output",
                    help=tr("file where the prompt is written (otherwise: displayed)"))

    ia = sous_commande("ia", "import", help=tr("create a project from an AI's answer"))
    ia.add_argument("reponse", help=tr("file containing the AI's answer"))
    ia.add_argument("-o", "--sortie", "--output", help=tr("JSON project to create"))
    ia.add_argument("--base", help=tr("project whose settings are reused (format, hand, music…)"))
    ia.add_argument("--short", action="store_true", help=tr("Short format (1080 × 1920, fast-paced)"))

    na = sous_commande("narrations", help=tr("export the voice-over texts (01.txt, 02.txt…)"))
    na.add_argument("projet")
    na.add_argument("dossier")

    vo = sous_commande("voix", "voice", help=tr("attach a folder's audio files to the scenes"))
    vo.add_argument("projet")
    vo.add_argument("dossier")

    ol = sous_commande("ollama", help=tr("have the project written by a local Ollama model"))
    ol.add_argument("texte", help=tr("source text file"))
    ol.add_argument("-o", "--sortie", "--output", help=tr("JSON project to create"))
    ol.add_argument("--duree", "--duration", type=float, default=3)
    ol.add_argument("--ton", "--tone", default="")
    ol.add_argument("--short", action="store_true", help=tr("YouTube Short: vertical, under a minute"))
    ol.add_argument("--modele", "--model", help=tr("Ollama model (otherwise: the one from the Settings)"))

    cl = sous_commande("claude", help=tr("have the project written by Claude (subscription, through Claude Code)"))
    cl.add_argument("texte", help=tr("source text file"))
    cl.add_argument("-o", "--sortie", "--output", help=tr("JSON project to create"))
    cl.add_argument("--duree", "--duration", type=float, default=3)
    cl.add_argument("--ton", "--tone", default="")
    cl.add_argument("--short", action="store_true", help=tr("YouTube Short: vertical, under a minute"))
    cl.add_argument("--modele", "--model",
                    help=tr("Claude model: sonnet, opus… (otherwise: the one from the Settings)"))

    tt = sous_commande("tts", help=tr("generate the voice-overs of the narrations with Qwen3-TTS"))
    tt.add_argument("projet")
    tt.add_argument("--toutes", "--all", action="store_true",
                    help=tr("also regenerate the up-to-date voice-overs"))

    il = sous_commande("illustrations", help=tr("prepare the image prompts (batches of 10) for ChatGPT"))
    il.add_argument("projet")
    il.add_argument("-o", "--sortie", "--output", help=tr("text file of the prompts (otherwise: displayed)"))
    il.add_argument("--scenes", help=tr("numbers of the scenes (default: “image and text” scenes and titles)"))

    im = sous_commande("images", help=tr("attach the images of one or more zip files to the scenes"))
    im.add_argument("projet")
    im.add_argument("fichiers", nargs="+", help=tr("zip or images"))

    de = sous_commande("dessiner", "draw",
                  help=tr("have the illustrations drawn by ChatGPT (Codex, subscription)"))
    de.add_argument("projet")
    de.add_argument("--scenes", help=tr("numbers of the scenes (default: “image and text” scenes and titles)"))
    de.add_argument("--toutes", "--all", action="store_true",
                    help=tr("also redraw the scenes already illustrated"))
    de.add_argument("--moteur", "--engine", choices=["chatgpt", "comfyui"],
                    help=tr("default: the one from the Settings"))

    au = sous_commande("auto", help=tr("fully automatic: script, illustrations, voice-over and video"))
    au.add_argument("texte", help=tr("source text file"))
    au.add_argument("--duree", "--duration", type=float, default=3)
    au.add_argument("--ton", "--tone", default="")
    au.add_argument("--short", action="store_true", help=tr("YouTube Short: vertical, under a minute"))
    au.add_argument("--redacteur", "--writer", choices=["claude", "ollama"], default="claude",
                    help=tr("who writes the script"))
    au.add_argument("--moteur", "--engine", choices=["chatgpt", "comfyui"],
                    help=tr("illustrations (default: the one from the Settings)"))
    au.add_argument("--sans", "--skip", default="", help=tr("steps to skip, e.g. illustrations,video"))
    au.add_argument("-o", "--sortie", "--output",
                    help=tr("JSON project to create (default: Documents\\Whiteboard Studio\\date-title)"))

    cf = sous_commande("comfyui", help=tr("install or check ComfyUI (local illustrations)"))
    cf.add_argument("action", choices=["installer", "verifier", "essai", *ALIAS_ACTIONS_COMFYUI])
    cf.add_argument("--dossier", "--dir",
                    help=tr("installer: an existing ComfyUI, or the folder where it will be installed"))
    cf.add_argument("--modeles", "--models",
                    help=tr("installer: comma-separated list (z-image-turbo,flux2-klein-4b,ltx-2.5); "
                            "without this option, the questions are asked"))
    cf.add_argument("--jeton", "--token", default="",
                    help=tr("Hugging Face token (restricted-access models, e.g. LTX-2.5)"))
    cf.add_argument("--par-defaut", "--as-default", action="store_true",
                    help=tr("installer: ComfyUI becomes the default engine"))

    vi = sous_commande("verifier-ia", "check-ai", help=tr("check Claude Code and Codex (installed, logged in)"))
    vi.add_argument("--outil", "--tool", choices=["claude", "codex", "tous", *ALIAS_OUTILS], default="tous")
    vi.add_argument("--sans-essai", "--no-test", action="store_true",
                    help=tr("Claude: do not send a test question"))

    mi = sous_commande("miniature", "thumbnail", help=tr("make a project's YouTube thumbnail (PNG)"))
    mi.add_argument("projet")
    mi.add_argument("-o", "--sortie", "--output", help=tr("PNG file (default: project-name_thumbnail.png)"))
    mi.add_argument("--scene", type=int,
                    help=tr("number of the scene to use (default: the most telling one)"))
    mi.add_argument("--texte", "--text", default="",
                    help=tr("thumbnail text (default: the AI's, otherwise the title)"))

    pu = sous_commande("publication", "publish",
                  help=tr("display the publication sheet (titles, description, hashtags…)"))
    pu.add_argument("projet")
    pu.add_argument("-o", "--sortie", "--output", help=tr("text file (otherwise: displayed)"))

    sh = sous_commande("short", help=tr("turn a project into a Short: vertical, fast-paced, subtitles"))
    sh.add_argument("projet")
    sh.add_argument("-o", "--sortie", "--output",
                    help=tr("JSON project to create (default: project-name_short.json)"))
    sh.add_argument("--sous-titres", "--subtitles", choices=["", "simple", "karaoke"], default="karaoke")

    args = ap.parse_args(argv)
    # Forme anglaise d'un choix : le code ci-dessous ne lit que la valeur française.
    if args.commande == "comfyui":
        args.action = ALIAS_ACTIONS_COMFYUI.get(args.action, args.action)
    elif args.commande == "verifier-ia":
        args.outil = ALIAS_OUTILS.get(args.outil, args.outil)
    if getattr(args, "lang", None):
        definir_langue(args.lang)       # déjà appliquée plus haut, sauf option abrégée (« --la es ») : la valeur retenue fait foi

    if args.commande is None:
        _lancer(langue=getattr(args, "lang", None))
        return 0

    from .projet import Projet, depuis_plan_texte

    if args.commande == "demo":
        from .demo import creer_demo
        chemin = creer_demo(args.dossier)
        print(tr("Demonstration project created: {path}", path=chemin))
        print(tr('To render the video: python -m whiteboard rendu "{path}"', path=chemin))
        return 0

    if args.commande == "plan":
        source = Path(args.fichier)
        p = Projet(scenes=depuis_plan_texte(source.read_text(encoding="utf-8")), langue=langue_courante())
        sortie = Path(args.sortie) if args.sortie else source.with_suffix(".json")
        p.enregistrer(sortie)
        print(tr_n("{n} scene → {output}", "{n} scenes → {output}", len(p.scenes), n=len(p.scenes), output=sortie))
        return 0

    if args.commande == "prompt":
        from .ia import construire_prompt
        texte = Path(args.texte).read_text(encoding="utf-8", errors="replace")
        prompt = construire_prompt(texte, 0.75 if args.short and args.duree == 3 else args.duree, args.ton,
                                   short=args.short, langue=langue_courante())
        if args.sortie:
            Path(args.sortie).write_text(prompt, encoding="utf-8")
            print(tr_n("Prompt written to {output} ({n} character).", "Prompt written to {output} ({n} characters).",
                       len(prompt), n=len(prompt), output=args.sortie))
        else:
            sys.stdout.reconfigure(encoding="utf-8")
            print(prompt)
        return 0

    if args.commande == "ia":
        from .ia import projet_depuis_ia
        reponse = Path(args.reponse).read_text(encoding="utf-8", errors="replace")
        base = Projet.charger(args.base) if args.base else None
        p, remarques = projet_depuis_ia(reponse, base, short=args.short)
        sortie = Path(args.sortie) if args.sortie else Path(args.reponse).with_suffix(".json")
        p.enregistrer(sortie)
        for r in remarques:
            print("  •", r)
        print(tr_n("{n} scene → {output}", "{n} scenes → {output}", len(p.scenes), n=len(p.scenes), output=sortie))
        return 0

    if args.commande in ("narrations", "voix"):
        from .ia import associer_voix, exporter_narrations
        p = Projet.charger(args.projet)
        if args.commande == "narrations":
            n = exporter_narrations(p, args.dossier)
            print(tr_n("{n} narration written to {folder}", "{n} narrations written to {folder}", n, n=n,
                       folder=args.dossier))
        else:
            trouves = associer_voix(p, args.dossier)
            p.enregistrer(args.projet)
            for num, nom in trouves:
                print(tr("  scene {number} ← {name}", number=num, name=nom))
            print(tr_n("{n} voice-over attached; project saved.", "{n} voice-overs attached; project saved.",
                       len(trouves), n=len(trouves)))
        return 0

    if args.commande == "ollama":
        from .ia import construire_prompt, projet_depuis_ia
        from .ollama import generer
        r = Reglages.charger()
        if args.modele:
            r.ollama_modele = args.modele
        texte = Path(args.texte).read_text(encoding="utf-8", errors="replace")
        duree = 0.75 if args.short and args.duree == 3 else args.duree
        reponse = generer(construire_prompt(texte, duree, args.ton, short=args.short, langue=langue_courante()), r,
                          lambda t, st: _barre(min(0.99, len(t) / 6000),
                                               tr_n("{n} character", "{n} characters", st.caracteres, n=st.caracteres)))
        p, remarques = projet_depuis_ia(reponse, short=args.short)
        sortie = Path(args.sortie) if args.sortie else Path(args.texte).with_suffix(".json")
        p.enregistrer(sortie)
        print()
        for rq in remarques:
            print("  •", rq)
        print(tr_n("{n} scene → {output}", "{n} scenes → {output}", len(p.scenes), n=len(p.scenes), output=sortie))
        return 0

    if args.commande == "claude":
        from .forfait import ErreurForfait, generer_claude
        from .ia import construire_prompt, projet_depuis_ia
        r = Reglages.charger()
        if args.modele:
            r.claude_modele = args.modele
        texte = Path(args.texte).read_text(encoding="utf-8", errors="replace")
        duree = 0.75 if args.short and args.duree == 3 else args.duree
        try:
            reponse = generer_claude(construire_prompt(texte, duree, args.ton, short=args.short,
                                                     langue=langue_courante()), r,
                                     lambda s: _barre(min(0.99, s / 180), tr("Claude is writing… {n} s", n=int(s))))
        except ErreurForfait as e:
            print(f"\n{e}")
            return 2
        p, remarques = projet_depuis_ia(reponse, short=args.short)
        sortie = Path(args.sortie) if args.sortie else Path(args.texte).with_suffix(".json")
        p.enregistrer(sortie)
        print()
        for rq in remarques:
            print("  •", rq)
        print(tr_n("{n} scene → {output}", "{n} scenes → {output}", len(p.scenes), n=len(p.scenes), output=sortie))
        return 0

    if args.commande == "dessiner":
        from . import illustrations as I
        from . import comfyui
        from .forfait import Demande, generer_illustrations
        sys.stdout.reconfigure(encoding="utf-8")
        chemin = Path(args.projet)
        p = Projet.charger(chemin)
        r = Reglages.charger()
        if args.scenes:
            indices = [int(x) - 1 for x in args.scenes.split(",") if x.strip()]
        else:
            indices = [i for i, s in enumerate(p.scenes) if I.illustrable(s) and I.coche_par_defaut(s)]
        dossier = chemin.parent / f"{chemin.stem}_illustrations"
        demandes = I.preparer(p, indices)
        if not args.toutes:
            demandes = [d for d in demandes if I.manque_image(p, d, dossier)]
        p.enregistrer(chemin)  # les clés attribuées sont conservées
        if not demandes:
            print(tr("No scene to illustrate (already done? use --toutes or --scenes 2,4,…)."))
            return 0
        moteur = args.moteur or r.moteur_images
        if moteur == "comfyui":
            a_faire = comfyui.plan_prompts(p, demandes, r.comfyui_style)
            generer = comfyui.generer_illustrations
        else:
            a_faire = [Demande(d.cle, tr("scene {n}", n=d.index + 1),
                               I.prompt_image(p, d, r.style_illustrations, langue=p.langue))   # prompt ChatGPT : langue du projet
                       for d in demandes]
            generer = generer_illustrations
        images, problemes = generer(a_faire, dossier, r, lambda m: print(f"\r{m:<70}", end=""))
        print()
        if images:
            res = I.charger(p, images, dossier)
            p.enregistrer(chemin)
            for i, f in sorted(res.associees):
                print(tr("  scene {number} ← {name}", number=i + 1, name=Path(f).name))
        for pb in problemes:
            print("  •", pb)
        print(tr_n("{n} illustration of {total}; project saved.", "{n} illustrations of {total}; project saved.",
                   len(images), n=len(images), total=len(demandes)))
        return 0 if images or not problemes else 2

    if args.commande == "auto":
        from . import automatique
        sys.stdout.reconfigure(encoding="utf-8")
        sans = {e.strip() for e in args.sans.split(",") if e.strip()}
        texte = Path(args.texte).read_text(encoding="utf-8", errors="replace")
        duree = 0.75 if args.short and args.duree == 3 else args.duree
        bilan = automatique.tout_faire(
            texte, Reglages.charger(), duree=duree, ton=args.ton, short=args.short, redacteur=args.redacteur,
            moteur=args.moteur, etapes=tuple(e for e in automatique.ETAPES if e not in sans), sortie=args.sortie,
            afficher=lambda m: (sys.stdout.write(m), sys.stdout.flush()))
        print(tr("\nSummary:"))
        for ligne in bilan.lignes:
            print("  " + ligne)
        return 0 if bilan.ok else 2

    if args.commande == "comfyui":
        from . import comfyui
        from .forfait import Demande, ErreurForfait
        sys.stdout.reconfigure(encoding="utf-8")
        r = Reglages.charger()
        if args.action == "installer":
            choix = comfyui.Choix(dossier=args.dossier or "", jeton=args.jeton,
                                  modeles=[m.strip() for m in (args.modeles or "").split(",") if m.strip()],
                                  moteur_par_defaut=args.par_defaut)
            return comfyui.installer_interactif(r, choix, questions=not args.modeles)
        if args.action == "verifier":
            try:
                print(comfyui.verifier(r))
            except ErreurForfait as e:
                print(e)
                return 20
            return 0
        # essai : une image d'essai, à côté du dossier de configuration
        sortie = comfyui.JOURNAL.parent / "essai_comfyui"
        prompt = comfyui.prompt_final("A friendly lighthouse on a small rocky island, a seagull flying nearby",
                                      r.comfyui_style)
        images, problemes = comfyui.generer_illustrations([Demande("essai", tr("test"), prompt)], sortie, r,
                                                          lambda m: print(f"\r{m:<70}", end=""))
        print()
        for pb in problemes:
            print("  •", pb)
        if images:
            print(tr("Test image: {path}", path=images[0]))
        return 0 if images else 20

    if args.commande == "verifier-ia":
        from .forfait import ErreurForfait, trouver, verifier_claude, verifier_codex
        sys.stdout.reconfigure(encoding="utf-8")
        r = Reglages.charger()
        code = 0
        outils = ["claude", "codex"] if args.outil == "tous" else [args.outil]
        for outil in outils:
            commande = r.claude_commande if outil == "claude" else r.codex_commande
            if not trouver(outil, commande):
                print(tr("[missing]  {tool}: not installed.", tool=outil))
                code = max(code, 10)
                continue
            try:
                if outil == "claude":
                    print(tr("[ok]       {result}", result=verifier_claude(r, essai=not args.sans_essai)))
                else:
                    print(tr("[ok]       {result}", result=verifier_codex(r)))
            except ErreurForfait as e:
                print(tr("[to do]    {tool}: {error}", tool=outil, error=e))
                code = max(code, 20)
        return code

    if args.commande == "tts":
        from . import tts
        chemin = Path(args.projet)
        p = Projet.charger(chemin)
        dossier = chemin.parent / f"{chemin.stem}_voix"
        largeur = max(2, len(str(len(p.scenes))))
        r = Reglages.charger()
        empreintes = {i: tts.empreinte(s.narration, r, p) for i, s in enumerate(p.scenes) if s.narration.strip()}
        phrases = [tts.Phrase(p.scenes[i].narration.strip(), str(dossier / f"{i + 1:0{largeur}d}.wav"), i)
                   for i in empreintes
                   if args.toutes or not (p.scenes[i].audio and Path(p.scenes[i].audio).exists()
                                          and p.scenes[i].audio_empreinte == empreintes[i])]

        def afficher(msg):
            if msg.get("etat") == "fait":
                print(tr("  scene {number}: {duration} s", number=msg["cle"] + 1, duration=msg["duree"]))
            elif msg.get("message"):
                print(msg["message"])

        for f in tts.generer(phrases, r, afficher, persistant=False, projet=p):
            sc = p.scenes[f["cle"]]
            sc.audio, sc.caler_sur_audio, sc.audio_empreinte = f["fichier"], True, empreintes[f["cle"]]
        p.enregistrer(chemin)
        print(tr_n("{n} voice-over generated in {folder}; project saved.",
                   "{n} voice-overs generated in {folder}; project saved.", len(phrases), n=len(phrases), folder=dossier))
        return 0

    if args.commande in ("illustrations", "images"):
        from . import illustrations as I
        chemin = Path(args.projet)
        p = Projet.charger(chemin)
        if args.commande == "illustrations":
            if args.scenes:
                indices = [int(x) - 1 for x in args.scenes.split(",") if x.strip()]
            else:
                indices = [i for i, s in enumerate(p.scenes) if I.illustrable(s) and I.coche_par_defaut(s)]
            if not indices:
                print(tr("No scene to illustrate: use --scenes 2,4,…"))
                return 1
            textes = I.prompts(p, I.preparer(p, indices), langue=p.langue)     # les scènes décrites dans la langue du projet
            p.enregistrer(chemin)
            sortie = "\n\n" + "=" * 60 + "\n\n"
            contenu = sortie.join(f"LOT {k + 1}\n\n{t}" for k, t in enumerate(textes))
            if args.sortie:
                Path(args.sortie).write_text(contenu, encoding="utf-8")
                lots = tr_n("{total} batch", "{total} batches", len(textes), total=len(textes))
                print(tr_n("{n} image, {batches} → {output}", "{n} images, {batches} → {output}", len(indices),
                           n=len(indices), batches=lots, output=args.sortie))
            else:
                sys.stdout.reconfigure(encoding="utf-8")
                print(contenu)
            return 0
        res = I.charger(p, args.fichiers, chemin.parent / f"{chemin.stem}_illustrations")
        p.enregistrer(chemin)
        for i, f in sorted(res.associees):
            print(tr("  scene {number} ← {name}", number=i + 1, name=Path(f).name))
        for r in res.remarques:
            print("  •", r)
        print(tr_n("{n} illustration attached; project saved.", "{n} illustrations attached; project saved.",
                   len(res.associees), n=len(res.associees)))
        return 0

    if args.commande == "miniature":
        from . import publication as P
        chemin = Path(args.projet)
        p = Projet.charger(chemin)
        if not p.scenes:
            print(tr("The project contains no scene."))
            return 1
        scene = p.scenes[args.scene - 1] if args.scene else P.scene_miniature(p)
        sortie = args.sortie or str(chemin.with_name(chemin.stem + "_miniature.png"))
        P.exporter_miniature(p, scene, sortie, args.texte)
        print(tr("Thumbnail created: {path}", path=sortie))
        return 0

    if args.commande == "publication":
        from .publication import texte_publication
        p = Projet.charger(args.projet)
        fiche = texte_publication(p)
        if args.sortie:
            Path(args.sortie).write_text(fiche, encoding="utf-8")
            print(tr("Sheet written to {output}", output=args.sortie))
        else:
            sys.stdout.reconfigure(encoding="utf-8")
            print(fiche)
        return 0

    if args.commande == "short":
        from .ia import regler_short
        chemin = Path(args.projet)
        p = regler_short(Projet.charger(chemin))
        p.sous_titres = args.sous_titres
        sortie = Path(args.sortie) if args.sortie else chemin.with_name(chemin.stem + "_short.json")
        p.enregistrer(sortie)
        print(tr("Short project ({width} × {height}, “short” pacing, subtitles “{subtitles}”) → {output}",
                 width=p.largeur, height=p.hauteur, subtitles=p.sous_titres or tr("none"), output=sortie))
        return 0

    from .rendu import exporter
    chemin = Path(args.projet)
    p = Projet.charger(chemin)
    indices = None
    if args.scenes:
        indices = [int(x) - 1 for x in args.scenes.split(",") if x.strip()]
    sortie = args.sortie or str(chemin.with_name(chemin.stem + ("_apercu" if args.apercu else "") + ".mp4"))
    debut = time.time()
    exporter(p, sortie, _barre, echelle=0.5 if args.apercu else 1.0, indices=indices,
             fichiers_annexes=False if args.sans_annexes else None)
    print(tr("\nVideo created: {output}  ({seconds} s)", output=sortie, seconds=f"{time.time() - debut:.0f}"))
    if args.miniature and p.scenes:
        from . import publication as P
        png = str(Path(sortie).with_name(Path(sortie).stem + "_miniature.png"))
        P.exporter_miniature(p, P.scene_miniature(p), png)
        print(tr("Thumbnail created: {path}", path=png))
    return 0
