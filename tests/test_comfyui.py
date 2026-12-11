"""ComfyUI : testé avec un faux serveur qui imite son API HTTP (aucune carte graphique nécessaire)."""
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image

from whiteboard import comfyui as C
from whiteboard import config
from whiteboard import illustrations as I
from whiteboard.cli import main
from whiteboard.config import Reglages
from whiteboard.forfait import Demande, ErreurForfait
from whiteboard.projet import Projet, Scene


def _png(couleur=(255, 0, 0)) -> bytes:
    tampon = io.BytesIO()
    Image.new("RGB", (64, 64), couleur).save(tampon, "PNG")
    return tampon.getvalue()


class FauxComfy:
    """Le strict nécessaire de l'API de ComfyUI : /prompt, /history, /view, /models, /free…"""

    def __init__(self):
        self.recus: list[dict] = []
        self.mode = "ok"
        self.modeles = {"diffusion_models": ["z_image_turbo_bf16.safetensors"],
                        "text_encoders": ["qwen_3_4b.safetensors"], "vae": ["ae.safetensors"]}
        self.libere = 0
        self.fichier = b"x" * 300_000           # pour tester les téléchargements avec reprise
        self.coupure = False
        faux = self

        class Gestion(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code, d):
                corps = json.dumps(d).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def do_GET(self):
                if self.path == "/system_stats":
                    return self._json(200, {"system": {}})
                if self.path.startswith("/models/"):
                    return self._json(200, faux.modeles.get(self.path.split("/")[2], []))
                if self.path.startswith("/history/"):
                    ident = self.path.split("/")[2]
                    if faux.mode == "lent":
                        return self._json(200, {})
                    if faux.mode == "echec":
                        return self._json(200, {ident: {"status": {"status_str": "error", "messages": [
                            ["execution_error", {"node_type": "KSampler",
                                                 "exception_message": "CUDA out of memory"}]]}, "outputs": {}}})
                    return self._json(200, {ident: {"status": {"status_str": "success", "completed": True},
                                                    "outputs": {"9": {"images": [
                                                        {"filename": "illus_00001_.png", "subfolder": "whiteboard",
                                                         "type": "output"}]}}}})
                if self.path.startswith("/view"):
                    corps = _png()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(corps)))
                    self.end_headers()
                    return self.wfile.write(corps)
                if self.path.startswith("/fichier"):
                    debut = 0
                    plage = self.headers.get("Range")
                    if plage:
                        debut = int(plage.split("=")[1].split("-")[0])
                    reste = faux.fichier[debut:]
                    self.send_response(206 if plage else 200)
                    self.send_header("Content-Length", str(len(reste)))
                    self.end_headers()
                    if faux.coupure and not plage:
                        self.wfile.write(reste[:100_000])
                        self.wfile.flush()
                        self.connection.shutdown(2)
                        return
                    return self.wfile.write(reste)
                if self.path.startswith("/restreint"):
                    return self._json(401, {"error": "gated"})
                self._json(404, {})

            def do_POST(self):
                corps = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"null")
                if self.path == "/prompt":
                    faux.recus.append(corps["prompt"])
                    if faux.mode == "refus":
                        return self._json(400, {"error": {"message": "Prompt outputs failed validation"},
                                                "node_errors": {"28": {"class_type": "UNETLoader", "errors": [
                                                    {"message": "Value not in list",
                                                     "details": "unet_name: 'x' not in []"}]}}})
                    return self._json(200, {"prompt_id": f"id{len(faux.recus)}"})
                if self.path == "/free":
                    faux.libere += 1
                self._json(200, {})

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Gestion)
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()


@pytest.fixture
def faux(tmp_path, monkeypatch):
    f = FauxComfy()
    monkeypatch.setattr(config, "FICHIER_CONFIG", tmp_path / "config.json")
    yield f
    f.serveur.shutdown()


def _reglages(faux, **kw) -> Reglages:
    return Reglages(moteur_images="comfyui", comfyui_url=faux.url, comfyui_redacteur="aucun", **kw)


def _projet() -> Projet:
    return Projet(scenes=[
        Scene(modele="titre", titre="Le thé", texte="Une histoire", narration="Voici l'histoire du thé."),
        Scene(modele="libre", titre="Les origines", texte="En Chine", narration="Tout commence en Chine."),
    ])


def test_workflows_au_format_api():
    z = C.workflow_z_image("un phare", 42, 768, 1024)
    assert z["27"]["inputs"]["text"] == "un phare" and z["3"]["inputs"]["seed"] == 42
    assert z["13"]["inputs"]["width"] == 768 and z["3"]["inputs"]["steps"] == 8
    assert z["30"]["inputs"]["type"] == "lumina2"
    k = C.workflow_flux2_klein("un phare", 7)
    assert k["73"]["inputs"]["noise_seed"] == 7 and k["62"]["inputs"]["steps"] == 4
    assert k["71"]["inputs"]["type"] == "flux2"
    # Chaque lien pointe vers un nœud existant
    for wf in (z, k):
        for n in wf.values():
            for v in n["inputs"].values():
                if isinstance(v, list):
                    assert v[0] in wf


def test_workflow_perso(tmp_path):
    wf = {"1": {"class_type": "CLIPTextEncode", "inputs": {"text": "{PROMPT}, beau", "clip": ["2", 0]}},
          "2": {"class_type": "KSampler", "inputs": {"seed": 1, "width": "{LARGEUR}"}}}
    f = tmp_path / "wf.json"
    f.write_text(json.dumps(wf))
    r = C.workflow_perso(f, "un chat", 99, 640, 480)
    assert r["1"]["inputs"]["text"] == "un chat, beau" and r["2"]["inputs"] == {"seed": 99, "width": 640}
    # Sans repère : le premier CLIPTextEncode reçoit le prompt
    wf["1"]["inputs"]["text"] = "ancien"
    f.write_text(json.dumps(wf))
    assert C.workflow_perso(f, "un chien", 1, 1, 1)["1"]["inputs"]["text"] == "un chien"
    f.write_text(json.dumps({"nodes": [], "links": []}))  # format de l'interface, pas de l'API
    with pytest.raises(ErreurForfait, match="format API"):
        C.workflow_perso(f, "x", 1, 1, 1)


def test_lire_descriptions():
    assert C.lire_descriptions('Voici :\n```json\n{"illus_01": "A teapot", "illus_02.png": "A map"}\n```') == \
        {"illus_01": "A teapot", "illus_02": "A map"}
    assert C.lire_descriptions('{"images": [{"cle": "illus_03", "description": "A boat"}]}') == {"illus_03": "A boat"}
    assert C.lire_descriptions("pas de json") == {}


def test_plan_et_redaction_simple():
    p = _projet()
    demandes = I.preparer(p, [0, 1], {1: "une carte de la Chine ancienne"})
    plan = C.plan_prompts(p, demandes)
    assert "illus_01" in plan.consigne and "Tout commence en Chine" in plan.consigne
    finales, remarques = C.rediger(plan, Reglages(comfyui_redacteur="aucun"))
    assert not remarques and [d.cle for d in finales] == ["illus_01", "illus_02"]
    assert finales[1].prompt.startswith("une carte de la Chine ancienne. Style: flat vector")
    assert "Voici l'histoire du thé" in finales[0].prompt


def test_redaction_par_ollama_et_repli(monkeypatch):
    from whiteboard import ollama
    p = _projet()
    plan = C.plan_prompts(p, I.preparer(p, [0, 1]))
    monkeypatch.setattr(ollama, "generer", lambda *a, **k: '{"illus_01": "A steaming teapot"}')
    finales, remarques = C.rediger(plan, Reglages(comfyui_redacteur="ollama", comfyui_style="ink"))
    assert finales[0].prompt == "A steaming teapot. Style: ink."
    assert "illus_02" in remarques[0]

    def panne(*a, **k):
        raise ollama.ErreurOllama("Ollama ne répond pas")
    monkeypatch.setattr(ollama, "generer", panne)
    finales, remarques = C.rediger(plan, Reglages(comfyui_redacteur="ollama"))
    assert len(finales) == 2 and "Ollama ne répond pas" in remarques[0]


def test_generation_et_rattachement(faux, tmp_path):
    p = _projet()
    demandes = I.preparer(p, [0, 1])
    dossier = tmp_path / "projet_illustrations"
    images, problemes = C.generer_illustrations(C.plan_prompts(p, demandes), dossier, _reglages(faux))
    assert problemes == [] and [i.name for i in images] == ["illus_01.png", "illus_02.png"]
    assert len(faux.recus) == 2 and faux.libere == 1  # serveur déjà lancé : seulement sa mémoire vidéo vidée
    graines = {wf["3"]["inputs"]["seed"] for wf in faux.recus}
    assert len(graines) == 2
    res = I.charger(p, images, dossier)
    assert sorted(i for i, _ in res.associees) == [0, 1] and Path(p.scenes[1].image).name == "illus_02.png"


def test_modele_absent_et_refus(faux, tmp_path):
    faux.modeles["diffusion_models"] = []
    images, problemes = C.generer_illustrations([Demande("illus_01", "scène 1", "x")], tmp_path, _reglages(faux))
    assert not images and "z_image_turbo_bf16" in problemes[0] and "installer" in problemes[0]
    faux.modeles["diffusion_models"] = ["z_image_turbo_bf16.safetensors"]
    faux.mode = "refus"
    images, problemes = C.generer_illustrations([Demande("a", "scène 1", "x"), Demande("b", "scène 2", "y")],
                                                tmp_path, _reglages(faux))
    assert "fichier de modèle manque" in problemes[0] and "1 image suivante non tentée" in problemes[1]


def test_echec_memoire_puis_suite(faux, tmp_path):
    faux.mode = "echec"
    images, problemes = C.generer_illustrations([Demande("a", "scène 1", "x"), Demande("b", "scène 2", "y")],
                                                tmp_path, _reglages(faux))
    assert not images and len(problemes) == 2 and "Mémoire vidéo insuffisante" in problemes[0]


def test_arret(faux, tmp_path):
    faux.mode = "lent"
    arret = threading.Event()
    threading.Timer(1.0, arret.set).start()
    images, problemes = C.generer_illustrations([Demande("a", "scène 1", "x")], tmp_path, _reglages(faux),
                                                arret=arret)
    assert not images and "arrêtée" in problemes[0]


def test_comfyui_introuvable(tmp_path):
    r = Reglages(comfyui_url="http://127.0.0.1:9", comfyui_dossier=str(tmp_path / "rien"))
    images, problemes = C.generer_illustrations([Demande("a", "scène 1", "x")], tmp_path, r)
    assert not images and "introuvable" in problemes[0]


def _faux_comfyui(racine: Path) -> Path:
    (racine / "ComfyUI" / "comfy").mkdir(parents=True)
    (racine / "ComfyUI" / "main.py").write_text("")
    (racine / "python_embeded").mkdir()
    (racine / "python_embeded" / "python.exe").write_text("")
    (racine / "python_embeded" / "python").write_text("")
    return racine


def test_installation_detectee_et_modeles(tmp_path):
    racine = _faux_comfyui(tmp_path / "ComfyUI_windows_portable")
    for chemin in (racine, racine / "ComfyUI", tmp_path):
        inst = C.installation(chemin)
        assert inst and inst.portable and inst.racine == racine and inst.python
    assert len(C.modeles_presents(inst, "z-image-turbo")) == 3
    for f in C.MODELES["z-image-turbo"].fichiers:
        (inst.modeles / f.dossier).mkdir(parents=True, exist_ok=True)
        (inst.modeles / f.dossier / f.nom).write_bytes(b"")
    assert C.modeles_presents(inst, "z-image-turbo") == []
    # Klein partage l'encodeur de texte : il ne manque que deux fichiers
    assert [f.nom for f in C.modeles_presents(inst, "flux2-klein-4b")] == ["flux-2-klein-4b.safetensors",
                                                                           "flux2-vae.safetensors"]
    assert "Z-Image Turbo : complet" in C.verifier(Reglages(comfyui_dossier=str(racine),
                                                            comfyui_url="http://127.0.0.1:9"))


def test_telechargement_avec_reprise(faux, tmp_path, monkeypatch):
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    faux.coupure = True
    sortie = tmp_path / "modeles" / "m.safetensors"
    C.telecharger(faux.url + "/fichier", sortie, afficher=lambda m: None)
    assert sortie.read_bytes() == faux.fichier and not sortie.with_name("m.safetensors.part").exists()
    with pytest.raises(ErreurForfait, match="licence"):
        C.telecharger(faux.url + "/restreint", tmp_path / "r.bin", afficher=lambda m: None)


def test_installer_sans_question(faux, tmp_path, monkeypatch):
    racine = _faux_comfyui(tmp_path / "ComfyUI_windows_portable")
    f = C.Fichier("vae", "ae.safetensors", faux.url + "/fichier", 0.0)
    monkeypatch.setitem(C.MODELES, "z-image-turbo",
                        C.Modele("z-image-turbo", "Z-Image Turbo", "image", (f,)))
    r = Reglages()
    code = C.installer_interactif(r, C.Choix(dossier=str(racine), modeles=["z-image-turbo"]), questions=False)
    assert code == 0 and (racine / "ComfyUI" / "models" / "vae" / "ae.safetensors").is_file()
    relu = Reglages.charger()
    assert relu.comfyui_dossier == str(racine) and relu.moteur_images == "chatgpt"  # ChatGPT reste le défaut
    C.installer_interactif(r, C.Choix(dossier=str(racine), modeles=["z-image-turbo"], moteur_par_defaut=True),
                           questions=False)
    assert Reglages.charger().moteur_images == "comfyui"


def test_cli_dessiner_avec_comfyui(faux, tmp_path, capsys):
    _reglages(faux).enregistrer()
    chemin = tmp_path / "the.json"
    _projet().enregistrer(chemin)
    assert main(["dessiner", str(chemin), "--moteur", "comfyui"]) == 0
    p = Projet.charger(chemin)
    assert Path(p.scenes[0].image).name == "illus_01.png" and Path(p.scenes[0].image).is_file()
    assert "2 illustration(s) sur 2" in capsys.readouterr().out


SCENARIO = {"titre_video": "Le thé", "scenes": [
    {"modele": "titre", "titre": "Le thé", "texte": "Une histoire", "image": "", "narration": "Voici le thé."},
    {"modele": "libre", "titre": "Les origines", "texte": "En Chine", "image": "", "narration": "En Chine."},
]}


def test_tout_automatique(faux, tmp_path, monkeypatch):
    from whiteboard import automatique, forfait
    monkeypatch.setattr(forfait, "generer_claude", lambda *a, **k: json.dumps(SCENARIO))
    bilan = automatique.tout_faire("Un texte sur le thé.", _reglages(faux), short=True, racine=tmp_path,
                                   afficher=lambda m: None)
    texte = "\n".join(bilan.lignes)
    assert bilan.ok and bilan.projet.parent.parent == tmp_path and bilan.projet.name == "le-the.json"
    assert "Illustrations : 2 sur 2" in texte and "Voix off : non générées" in texte
    assert bilan.video.is_file() and bilan.miniature.is_file()
    p = Projet.charger(bilan.projet)
    assert all(Path(s.image).name.startswith("illus_") for s in p.scenes)


def test_nom_court_et_dossier(tmp_path):
    from whiteboard import automatique
    assert automatique.nom_court("Le thé : une histoire !") == "le-the-une-histoire"
    p = Projet(scenes=[Scene(modele="titre", titre="Été")])
    premier = automatique.chemin_projet_auto(p, tmp_path)
    premier.parent.mkdir(parents=True)
    (premier.parent / "x").write_text("")
    assert automatique.chemin_projet_auto(p, tmp_path).parent.name.endswith("-ete-2")


def _fichier(chemin: Path) -> Path:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text("")
    return chemin


def test_python_d_un_comfyui_non_portable(tmp_path, monkeypatch):
    """D:\\AI\\ComfyUI\\ComfyUI : le Python est dans un venv voisin, ou désigné par un .bat de lancement."""
    exe = (lambda d: d / "Scripts" / "python.exe") if C.sys.platform == "win32" else (lambda d: d / "bin" / "python")
    comfy = tmp_path / "AI" / "ComfyUI" / "ComfyUI"
    (comfy / "comfy").mkdir(parents=True)
    (comfy / "main.py").write_text("")
    inst = C.installation(comfy)
    assert inst and not inst.portable and inst.python is None
    # 1. un venv à côté du dossier ComfyUI
    venv = _fichier(exe(tmp_path / "AI" / "ComfyUI" / "venv"))
    assert C.candidats_python(comfy) == [venv]
    # 2. un .bat de lancement qui désigne un autre Python : il passe devant
    autre = _fichier(tmp_path / "AI" / "ComfyUI" / "py311" / "python.exe")
    (tmp_path / "AI" / "ComfyUI" / "lancer.bat").write_text('@echo off\r\n"%~dp0py311\\python.exe" ComfyUI\\main.py\r\n')
    assert C.candidats_python(comfy)[0] == autre
    # 3. le premier qui fonctionne vraiment est retenu ; un Python imposé passe avant tout
    monkeypatch.setattr(C, "python_valide", lambda p, strict=False: p == venv)
    assert C.choisir_python(inst) == venv
    impose = _fichier(tmp_path / "ailleurs" / "python.exe")
    assert C.choisir_python(inst, str(impose)) == impose


def test_python_d_une_autre_appli_doit_contenir_comfyui(tmp_path, monkeypatch):
    comfy = tmp_path / "AI" / "ComfyUI" / "ComfyUI"
    (comfy / "comfy").mkdir(parents=True)
    (comfy / "main.py").write_text("")
    voisin = tmp_path / "AI" / "film-studio" / ".venv"
    _fichier(voisin / "pyvenv.cfg")
    py = _fichier((voisin / "Scripts" / "python.exe") if C.sys.platform == "win32" else (voisin / "bin" / "python"))
    assert C.candidats_python(comfy) == [py]
    vus = []
    monkeypatch.setattr(C, "python_valide", lambda p, strict=False: vus.append(strict) or strict)
    assert C.choisir_python(C.installation(comfy)) == py and vus == [True]
