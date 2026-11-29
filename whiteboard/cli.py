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
(Ollama, Claude, Codex, ComfyUI et Qwen3-TTS utilisent les réglages enregistrés depuis l'interface.)
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path


def _barre(f: float, msg: str) -> None:
    n = int(f * 30)
    sys.stdout.write(f"\r[{'#' * n}{'.' * (30 - n)}] {f * 100:5.1f} %  {msg[:60]:<60}")
    sys.stdout.flush()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="whiteboard", description="Vidéos « main qui dessine ».")
    sous = ap.add_subparsers(dest="commande")

    r = sous.add_parser("rendu", help="fabriquer la vidéo d'un projet")
    r.add_argument("projet")
    r.add_argument("-o", "--sortie", help="fichier MP4 (par défaut : à côté du projet)")
    r.add_argument("--apercu", action="store_true", help="rendu rapide en basse définition")
    r.add_argument("--scenes", help="numéros des scènes à rendre, ex. 1,3")
    r.add_argument("--sans-annexes", action="store_true", help="ne pas écrire le .srt ni la fiche de publication")
    r.add_argument("--miniature", action="store_true", help="écrire aussi la miniature (PNG) à côté de la vidéo")

    dm = sous.add_parser("demo", help="créer le projet de démonstration")
    dm.add_argument("dossier", nargs="?", default="demo")

    pl = sous.add_parser("plan", help="créer un projet depuis un plan texte (# Titre / texte)")
    pl.add_argument("fichier")
    pl.add_argument("-o", "--sortie", help="projet JSON à créer")

    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0].lower().endswith(".json"):  # double-clic sur un projet
        from .gui import lancer
        lancer(argv[0])
        return 0
    pr = sous.add_parser("prompt", help="préparer le prompt « texte → vidéo » pour une IA")
    pr.add_argument("texte", help="fichier texte source")
    pr.add_argument("--duree", type=float, default=3, help="durée visée en minutes (défaut 3)")
    pr.add_argument("--ton", default="", help="public et ton souhaités")
    pr.add_argument("--short", action="store_true", help="Short YouTube : vertical, moins d'une minute")
    pr.add_argument("-o", "--sortie", help="fichier où écrire le prompt (sinon : affiché)")

    ia = sous.add_parser("ia", help="créer un projet à partir de la réponse d'une IA")
    ia.add_argument("reponse", help="fichier contenant la réponse de l'IA")
    ia.add_argument("-o", "--sortie", help="projet JSON à créer")
    ia.add_argument("--base", help="projet dont on reprend les réglages (format, main, musique…)")
    ia.add_argument("--short", action="store_true", help="format Short (1080 × 1920, rythme rapide)")

    na = sous.add_parser("narrations", help="exporter les textes de voix off (01.txt, 02.txt…)")
    na.add_argument("projet")
    na.add_argument("dossier")

    vo = sous.add_parser("voix", help="rattacher les fichiers audio d'un dossier aux scènes")
    vo.add_argument("projet")
    vo.add_argument("dossier")

    ol = sous.add_parser("ollama", help="faire rédiger le projet par un modèle Ollama local")
    ol.add_argument("texte", help="fichier texte source")
    ol.add_argument("-o", "--sortie", help="projet JSON à créer")
    ol.add_argument("--duree", type=float, default=3)
    ol.add_argument("--ton", default="")
    ol.add_argument("--short", action="store_true", help="Short YouTube : vertical, moins d'une minute")
    ol.add_argument("--modele", help="modèle Ollama (sinon : celui des réglages)")

    cl = sous.add_parser("claude", help="faire rédiger le projet par Claude (abonnement, via Claude Code)")
    cl.add_argument("texte", help="fichier texte source")
    cl.add_argument("-o", "--sortie", help="projet JSON à créer")
    cl.add_argument("--duree", type=float, default=3)
    cl.add_argument("--ton", default="")
    cl.add_argument("--short", action="store_true", help="Short YouTube : vertical, moins d'une minute")
    cl.add_argument("--modele", help="modèle Claude : sonnet, opus… (sinon : celui des réglages)")

    tt = sous.add_parser("tts", help="générer les voix off des narrations avec Qwen3-TTS")
    tt.add_argument("projet")
    tt.add_argument("--toutes", action="store_true", help="regénérer aussi les voix à jour")

    il = sous.add_parser("illustrations", help="préparer les prompts d'images (lots de 10) pour ChatGPT")
    il.add_argument("projet")
    il.add_argument("-o", "--sortie", help="fichier texte des prompts (sinon : affichés)")
    il.add_argument("--scenes", help="numéros des scènes (défaut : scènes « image et texte » et titres)")

    im = sous.add_parser("images", help="rattacher aux scènes les images d'un ou plusieurs zip")
    im.add_argument("projet")
    im.add_argument("fichiers", nargs="+", help="zip ou images")

    de = sous.add_parser("dessiner", help="faire dessiner les illustrations par ChatGPT (Codex, abonnement)")
    de.add_argument("projet")
    de.add_argument("--scenes", help="numéros des scènes (défaut : scènes « image et texte » et titres)")
    de.add_argument("--toutes", action="store_true", help="redessiner aussi les scènes déjà illustrées")
    de.add_argument("--moteur", choices=["chatgpt", "comfyui"], help="défaut : celui des réglages")

    au = sous.add_parser("auto", help="tout automatique : scénario, illustrations, voix off et vidéo")
    au.add_argument("texte", help="fichier texte source")
    au.add_argument("--duree", type=float, default=3)
    au.add_argument("--ton", default="")
    au.add_argument("--short", action="store_true", help="Short YouTube : vertical, moins d'une minute")
    au.add_argument("--redacteur", choices=["claude", "ollama"], default="claude", help="qui écrit le scénario")
    au.add_argument("--moteur", choices=["chatgpt", "comfyui"], help="illustrations (défaut : celui des réglages)")
    au.add_argument("--sans", default="", help="étapes à sauter, ex. illustrations,video")
    au.add_argument("-o", "--sortie", help="projet JSON à créer (défaut : Documents\\Whiteboard Studio\\date-titre)")

    cf = sous.add_parser("comfyui", help="installer ou vérifier ComfyUI (illustrations en local)")
    cf.add_argument("action", choices=["installer", "verifier", "essai"])
    cf.add_argument("--dossier", help="installer : ComfyUI existant, ou dossier où l'installer")
    cf.add_argument("--modeles", help="installer : liste séparée par des virgules (z-image-turbo,flux2-klein-4b,"
                                      "ltx-2.5) ; sans cette option, les questions sont posées")
    cf.add_argument("--jeton", default="", help="jeton Hugging Face (modèles à accès restreint, ex. LTX-2.5)")
    cf.add_argument("--par-defaut", action="store_true", help="installer : ComfyUI devient le moteur par défaut")

    vi = sous.add_parser("verifier-ia", help="vérifier Claude Code et Codex (installés, connectés)")
    vi.add_argument("--outil", choices=["claude", "codex", "tous"], default="tous")
    vi.add_argument("--sans-essai", action="store_true", help="Claude : ne pas envoyer de question de test")

    mi = sous.add_parser("miniature", help="fabriquer la miniature YouTube (PNG) d'un projet")
    mi.add_argument("projet")
    mi.add_argument("-o", "--sortie", help="fichier PNG (par défaut : nom-du-projet_miniature.png)")
    mi.add_argument("--scene", type=int, help="numéro de la scène à utiliser (défaut : la plus parlante)")
    mi.add_argument("--texte", default="", help="texte de la miniature (défaut : celui de l'IA, sinon le titre)")

    pu = sous.add_parser("publication", help="afficher la fiche de publication (titres, description, hashtags…)")
    pu.add_argument("projet")
    pu.add_argument("-o", "--sortie", help="fichier texte (sinon : affichée)")

    sh = sous.add_parser("short", help="passer un projet en Short : vertical, rythme nerveux, sous-titres")
    sh.add_argument("projet")
    sh.add_argument("-o", "--sortie", help="projet JSON à créer (défaut : nom-du-projet_short.json)")
    sh.add_argument("--sous-titres", choices=["", "simple", "karaoke"], default="karaoke")

    args = ap.parse_args(argv)

    if args.commande is None:
        from .gui import lancer
        lancer()
        return 0

    from .projet import Projet, depuis_plan_texte

    if args.commande == "demo":
        from .demo import creer_demo
        chemin = creer_demo(args.dossier)
        print(f"Projet de démonstration créé : {chemin}")
        print(f"Pour fabriquer la vidéo : python -m whiteboard rendu \"{chemin}\"")
        return 0

    if args.commande == "plan":
        source = Path(args.fichier)
        p = Projet(scenes=depuis_plan_texte(source.read_text(encoding="utf-8")))
        sortie = Path(args.sortie) if args.sortie else source.with_suffix(".json")
        p.enregistrer(sortie)
        print(f"{len(p.scenes)} scène(s) → {sortie}")
        return 0

    if args.commande == "prompt":
        from .ia import construire_prompt
        texte = Path(args.texte).read_text(encoding="utf-8", errors="replace")
        prompt = construire_prompt(texte, 0.75 if args.short and args.duree == 3 else args.duree, args.ton,
                                   short=args.short)
        if args.sortie:
            Path(args.sortie).write_text(prompt, encoding="utf-8")
            print(f"Prompt écrit dans {args.sortie} ({len(prompt)} caractères).")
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
        print(f"{len(p.scenes)} scène(s) → {sortie}")
        return 0

    if args.commande in ("narrations", "voix"):
        from .ia import associer_voix, exporter_narrations
        p = Projet.charger(args.projet)
        if args.commande == "narrations":
            n = exporter_narrations(p, args.dossier)
            print(f"{n} narration(s) écrite(s) dans {args.dossier}")
        else:
            trouves = associer_voix(p, args.dossier)
            p.enregistrer(args.projet)
            for num, nom in trouves:
                print(f"  scène {num} ← {nom}")
            print(f"{len(trouves)} voix off rattachée(s) ; projet enregistré.")
        return 0

    if args.commande == "ollama":
        from .config import Reglages
        from .ia import construire_prompt, projet_depuis_ia
        from .ollama import generer
        r = Reglages.charger()
        if args.modele:
            r.ollama_modele = args.modele
        texte = Path(args.texte).read_text(encoding="utf-8", errors="replace")
        duree = 0.75 if args.short and args.duree == 3 else args.duree
        reponse = generer(construire_prompt(texte, duree, args.ton, short=args.short), r,
                          lambda t, st: _barre(min(0.99, len(t) / 6000), f"{st.caracteres} caractères"))
        p, remarques = projet_depuis_ia(reponse, short=args.short)
        sortie = Path(args.sortie) if args.sortie else Path(args.texte).with_suffix(".json")
        p.enregistrer(sortie)
        print()
        for rq in remarques:
            print("  •", rq)
        print(f"{len(p.scenes)} scène(s) → {sortie}")
        return 0

    if args.commande == "claude":
        from .config import Reglages
        from .forfait import ErreurForfait, generer_claude
        from .ia import construire_prompt, projet_depuis_ia
        r = Reglages.charger()
        if args.modele:
            r.claude_modele = args.modele
        texte = Path(args.texte).read_text(encoding="utf-8", errors="replace")
        duree = 0.75 if args.short and args.duree == 3 else args.duree
        try:
            reponse = generer_claude(construire_prompt(texte, duree, args.ton, short=args.short), r,
                                     lambda s: _barre(min(0.99, s / 180), f"Claude rédige… {int(s)} s"))
        except ErreurForfait as e:
            print(f"\n{e}")
            return 2
        p, remarques = projet_depuis_ia(reponse, short=args.short)
        sortie = Path(args.sortie) if args.sortie else Path(args.texte).with_suffix(".json")
        p.enregistrer(sortie)
        print()
        for rq in remarques:
            print("  •", rq)
        print(f"{len(p.scenes)} scène(s) → {sortie}")
        return 0

    if args.commande == "dessiner":
        from . import illustrations as I
        from .config import Reglages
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
            print("Aucune scène à illustrer (déjà faites ? utilisez --toutes ou --scenes 2,4,…).")
            return 0
        moteur = args.moteur or r.moteur_images
        if moteur == "comfyui":
            a_faire = comfyui.plan_prompts(p, demandes, r.comfyui_style)
            generer = comfyui.generer_illustrations
        else:
            a_faire = [Demande(d.cle, f"scène {d.index + 1}", I.prompt_image(p, d, r.style_illustrations))
                       for d in demandes]
            generer = generer_illustrations
        images, problemes = generer(a_faire, dossier, r, lambda m: print(f"\r{m:<70}", end=""))
        print()
        if images:
            res = I.charger(p, images, dossier)
            p.enregistrer(chemin)
            for i, f in sorted(res.associees):
                print(f"  scène {i + 1} ← {Path(f).name}")
        for pb in problemes:
            print("  •", pb)
        print(f"{len(images)} illustration(s) sur {len(demandes)} ; projet enregistré.")
        return 0 if images or not problemes else 2

    if args.commande == "auto":
        from . import automatique
        from .config import Reglages
        sys.stdout.reconfigure(encoding="utf-8")
        sans = {e.strip() for e in args.sans.split(",") if e.strip()}
        texte = Path(args.texte).read_text(encoding="utf-8", errors="replace")
        duree = 0.75 if args.short and args.duree == 3 else args.duree
        bilan = automatique.tout_faire(
            texte, Reglages.charger(), duree=duree, ton=args.ton, short=args.short, redacteur=args.redacteur,
            moteur=args.moteur, etapes=tuple(e for e in automatique.ETAPES if e not in sans), sortie=args.sortie,
            afficher=lambda m: (sys.stdout.write(m), sys.stdout.flush()))
        print("\nBilan :")
        for ligne in bilan.lignes:
            print("  " + ligne)
        return 0 if bilan.ok else 2

    if args.commande == "comfyui":
        from . import comfyui
        from .config import Reglages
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
        images, problemes = comfyui.generer_illustrations([Demande("essai", "essai", prompt)], sortie, r,
                                                          lambda m: print(f"\r{m:<70}", end=""))
        print()
        for pb in problemes:
            print("  •", pb)
        if images:
            print(f"Image d'essai : {images[0]}")
        return 0 if images else 20

    if args.commande == "verifier-ia":
        from .config import Reglages
        from .forfait import ErreurForfait, trouver, verifier_claude, verifier_codex
        sys.stdout.reconfigure(encoding="utf-8")
        r = Reglages.charger()
        code = 0
        outils = ["claude", "codex"] if args.outil == "tous" else [args.outil]
        for outil in outils:
            commande = r.claude_commande if outil == "claude" else r.codex_commande
            if not trouver(outil, commande):
                print(f"[absent]   {outil} : non installé.")
                code = max(code, 10)
                continue
            try:
                if outil == "claude":
                    print("[ok]       " + verifier_claude(r, essai=not args.sans_essai))
                else:
                    print("[ok]       " + verifier_codex(r))
            except ErreurForfait as e:
                print(f"[a faire]  {outil} : {e}")
                code = max(code, 20)
        return code

    if args.commande == "tts":
        from . import tts
        from .config import Reglages
        chemin = Path(args.projet)
        p = Projet.charger(chemin)
        dossier = chemin.parent / f"{chemin.stem}_voix"
        largeur = max(2, len(str(len(p.scenes))))
        r = Reglages.charger()
        empreintes = {i: tts.empreinte(s.narration, r) for i, s in enumerate(p.scenes) if s.narration.strip()}
        phrases = [tts.Phrase(p.scenes[i].narration.strip(), str(dossier / f"{i + 1:0{largeur}d}.wav"), i)
                   for i in empreintes
                   if args.toutes or not (p.scenes[i].audio and Path(p.scenes[i].audio).exists()
                                          and p.scenes[i].audio_empreinte == empreintes[i])]

        def afficher(msg):
            if msg.get("etat") == "fait":
                print(f"  scène {msg['cle'] + 1} : {msg['duree']} s")
            elif msg.get("message"):
                print(msg["message"])

        for f in tts.generer(phrases, r, afficher, persistant=False):
            sc = p.scenes[f["cle"]]
            sc.audio, sc.caler_sur_audio, sc.audio_empreinte = f["fichier"], True, empreintes[f["cle"]]
        p.enregistrer(chemin)
        print(f"{len(phrases)} voix off générée(s) dans {dossier} ; projet enregistré.")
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
                print("Aucune scène à illustrer : utilisez --scenes 2,4,…")
                return 1
            textes = I.prompts(p, I.preparer(p, indices))
            p.enregistrer(chemin)
            sortie = "\n\n" + "=" * 60 + "\n\n"
            contenu = sortie.join(f"LOT {k + 1}\n\n{t}" for k, t in enumerate(textes))
            if args.sortie:
                Path(args.sortie).write_text(contenu, encoding="utf-8")
                print(f"{len(indices)} image(s), {len(textes)} lot(s) → {args.sortie}")
            else:
                sys.stdout.reconfigure(encoding="utf-8")
                print(contenu)
            return 0
        res = I.charger(p, args.fichiers, chemin.parent / f"{chemin.stem}_illustrations")
        p.enregistrer(chemin)
        for i, f in sorted(res.associees):
            print(f"  scène {i + 1} ← {Path(f).name}")
        for r in res.remarques:
            print("  •", r)
        print(f"{len(res.associees)} illustration(s) rattachée(s) ; projet enregistré.")
        return 0

    if args.commande == "miniature":
        from . import publication as P
        chemin = Path(args.projet)
        p = Projet.charger(chemin)
        if not p.scenes:
            print("Le projet ne contient aucune scène.")
            return 1
        scene = p.scenes[args.scene - 1] if args.scene else P.scene_miniature(p)
        sortie = args.sortie or str(chemin.with_name(chemin.stem + "_miniature.png"))
        P.exporter_miniature(p, scene, sortie, args.texte)
        print(f"Miniature créée : {sortie}")
        return 0

    if args.commande == "publication":
        from .publication import texte_publication
        p = Projet.charger(args.projet)
        fiche = texte_publication(p)
        if args.sortie:
            Path(args.sortie).write_text(fiche, encoding="utf-8")
            print(f"Fiche écrite dans {args.sortie}")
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
        print(f"Projet Short ({p.largeur} × {p.hauteur}, rythme « short », sous-titres « {p.sous_titres or 'aucun'} ») "
              f"→ {sortie}")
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
    print(f"\nVidéo créée : {sortie}  ({time.time() - debut:.0f} s)")
    if args.miniature and p.scenes:
        from . import publication as P
        png = str(Path(sortie).with_name(Path(sortie).stem + "_miniature.png"))
        P.exporter_miniature(p, P.scene_miniature(p), png)
        print(f"Miniature créée : {png}")
    return 0
