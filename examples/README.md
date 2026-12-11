# Examples / Exemples / Ejemplos

Three ready-to-render projects that present Whiteboard Studio itself, one per language. They only use the built-in clip arts, icons and characters, so nothing else is needed.

Trois projets prêts à rendre, qui présentent Whiteboard Studio lui-même, un par langue. Ils n'utilisent que les cliparts, icônes et personnages intégrés : rien d'autre n'est nécessaire.

Tres proyectos listos para renderizar que presentan el propio Whiteboard Studio, uno por idioma. Solo usan los cliparts, iconos y personajes integrados: no hace falta nada más.

| File | Language of the interface | Language of the video |
|---|---|---|
| `intro_en.json` | any | English |
| `intro_fr.json` | any | French |
| `intro_es.json` | any | Spanish |

Render one (the `.srt` subtitles and the publication sheet are written next to the video):

```bash
uv run python -m whiteboard render examples/intro_en.json -o intro_en.mp4      # English (render = rendu)
uv run python -m whiteboard render examples/intro_fr.json -o intro_fr.mp4      # French
uv run python -m whiteboard render examples/intro_es.json -o intro_es.mp4      # Spanish
```

Open one in the interface to edit it:

```bash
uv run python -m whiteboard examples/intro_es.json --lang es
```

Each project has eight scenes — a title, one illustrated idea, four steps, a feature list, a comparison, a key figure, a character asking a question and the end card — with the narration of every scene and a filled publication block (YouTube titles, description, hashtags, thumbnail text, pinned comment). The video language is the project's `langue`: the preset samples, the end card ("Subscribe / Like / Comment" and its translations), the publication sheet headings and the subtitles follow it, whichever language the interface uses.

Chaque projet contient huit scènes — un titre, une idée illustrée, quatre étapes, une liste de fonctionnalités, une comparaison, un chiffre clé, un personnage qui pose une question et la fin de vidéo — avec la narration de chaque scène et un bloc de publication rempli. La langue de la vidéo est celle du projet (`langue`) : échantillons, fin de vidéo, fiche de publication et sous-titres la suivent, quelle que soit la langue de l'interface.

Cada proyecto tiene ocho escenas — un título, una idea ilustrada, cuatro pasos, una lista de funciones, una comparación, una cifra clave, un personaje que hace una pregunta y la tarjeta final — con la narración de cada escena y un bloque de publicación completo. El idioma del vídeo es el del proyecto (`langue`): muestras, tarjeta final, ficha de publicación y subtítulos lo siguen, sea cual sea el idioma de la interfaz.
