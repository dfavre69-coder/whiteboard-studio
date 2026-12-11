#!/bin/zsh
# Captures d'écran des fenêtres (anglais, espagnol) pour les README, puis mise à jour des liens.
# Ouvrir ce fichier (double-clic dans le Finder) : macOS demande une fois le droit « Enregistrement de l'écran ».
cd "$(dirname "$0")/.." || exit 1
uv run python outils/i18n_readme_captures.py
echo
read -k1 "?Terminé. Appuyez sur une touche pour fermer."
