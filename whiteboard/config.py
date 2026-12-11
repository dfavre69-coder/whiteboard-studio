"""Réglages de l'utilisateur (Ollama, Claude, ChatGPT, ComfyUI, Qwen3-TTS), communs à tous les projets."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path


def dossier_config() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return base / "WhiteboardStudio"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "whiteboard-studio"


FICHIER_CONFIG = dossier_config() / "config.json"

MODELES_TTS = [
    "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
    "Qwen/Qwen3-TTS-12Hz-0.6B-Base",
    "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice",
    "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice",
]
LANGUES_TTS = ["French", "Auto", "English", "German", "Spanish", "Italian", "Portuguese",
               "Chinese", "Japanese", "Korean", "Russian"]


@dataclass
class Reglages:
    # --- Ollama -----------------------------------------------------------
    ollama_url: str = "http://localhost:11434"
    ollama_modele: str = ""
    ollama_contexte: int = 32768
    ollama_temperature: float = 0.7
    ollama_sans_reflexion: bool = True     # « /no_think » + think=false : plus rapide, meilleur en rédaction
    ollama_liberer_vram: bool = True       # décharge le modèle après la réponse (place pour la synthèse vocale)
    # --- Qwen3-TTS ----------------------------------------------------------
    tts_python: str = ""                   # python.exe de l'environnement où « qwen-tts » est installé
    tts_modele: str = MODELES_TTS[0]       # identifiant Hugging Face ou dossier local
    tts_appareil: str = "cuda:0"
    tts_precision: str = "bfloat16"
    tts_langue: str = ""                   # "" = langue du projet
    tts_voix_reference: str = ""           # extrait audio de la voix à cloner (modèles « Base »)
    tts_texte_reference: str = ""          # ce qui est dit dans l'extrait (vide = mode « timbre seul »)
    tts_locuteur: str = ""                 # voix prédéfinie (modèles « CustomVoice »)
    tts_consigne: str = ""                 # consigne de style (modèles « CustomVoice »), facultative
    tts_temperature: float = 0.9
    tts_lot: int = 4                       # phrases générées ensemble par la carte graphique
    tts_garder_minutes: int = 5            # modèle gardé en mémoire entre deux générations (0 = non)
    voix_auto: bool = True                 # Assistant IA : voix off générées dès la création des scènes
    auto_illustrations: bool = True        # Assistant IA : puis illustrations dessinées (ChatGPT ou ComfyUI)
    auto_video: bool = True                # Assistant IA : puis vidéo exportée (avec miniature et fiche)
    # --- Illustrations générées par une IA d'images -----------------------------
    style_illustrations: str = ""          # vide = style par défaut (illustrations.STYLE_PAR_DEFAUT)
    moteur_images: str = "chatgpt"         # « chatgpt » (Codex, abonnement) ou « comfyui » (local)
    # --- ComfyUI (illustrations dessinées en local) ------------------------------
    comfyui_dossier: str = ""              # dossier de ComfyUI (portable ou non) ; vide = non installé
    comfyui_python: str = ""               # python.exe qui lance ComfyUI (vide = recherche automatique)
    comfyui_url: str = "http://127.0.0.1:8188"
    comfyui_modele: str = "z-image-turbo"  # « z-image-turbo », « flux2-klein-4b » ou « perso »
    comfyui_workflow: str = ""             # workflow personnalisé, exporté au format API
    comfyui_style: str = ""                # vide = comfyui.STYLE_LOCAL_PAR_DEFAUT (en anglais)
    comfyui_redacteur: str = "claude"      # qui écrit les prompts d'images : « claude », « ollama », « aucun »
    comfyui_largeur: int = 1024
    comfyui_hauteur: int = 1024
    comfyui_etapes: int = 0                # 0 = valeur conseillée du modèle (8 pour Z-Image, 4 pour Klein)
    comfyui_options: str = ""              # options de lancement de ComfyUI, ex. « --lowvram »
    comfyui_arreter_apres: bool = True     # arrêter ComfyUI (ou vider sa mémoire vidéo) après les images
    # --- Claude et ChatGPT avec l'abonnement (sans clé API) ----------------------
    claude_commande: str = ""              # chemin de claude.exe (vide = recherche automatique)
    claude_modele: str = ""                # « sonnet », « opus »… (vide = modèle par défaut de Claude Code)
    codex_commande: str = ""               # chemin de codex (vide = recherche automatique)
    codex_options: str = ""                # options de « codex exec » (vide = forfait.OPTIONS_CODEX_DEFAUT)
    # --- Interface ---------------------------------------------------------------------
    langue: str = ""                       # langue de l'interface : "" = celle du système

    @classmethod
    def charger(cls, chemin: Path | None = None) -> "Reglages":
        chemin = chemin or FICHIER_CONFIG
        try:
            d = json.loads(Path(chemin).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        noms = {f.name for f in fields(cls)}
        r = cls(**{k: v for k, v in d.items() if k in noms})
        return r

    def enregistrer(self, chemin: Path | None = None) -> None:
        chemin = Path(chemin or FICHIER_CONFIG)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
