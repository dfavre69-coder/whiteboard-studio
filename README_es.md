# Whiteboard Studio

[![English](https://img.shields.io/badge/README-English-4C8BF5?style=for-the-badge)](README.md) [![Français](https://img.shields.io/badge/README-Fran%C3%A7ais-4C8BF5?style=for-the-badge)](README_fr.md) ![Español](https://img.shields.io/badge/README-Espa%C3%B1ol-lightgrey?style=for-the-badge)

Cree vídeos explicativos de “mano que dibuja” (*whiteboard animation*) para YouTube: una mano sostiene un marcador, dibuja sus ilustraciones trazo a trazo, escribe sus títulos a mano y luego aparecen los colores. Voz en off y música de fondo incluidas; el MP4 exportado está listo para subir.

![Vista previa de un vídeo](docs/apercu_es.gif)

## Características

- **Asistente IA**: pegue un texto y la aplicación hace que **Claude** lo redacte directamente (con su suscripción, sin clave de API) o que lo redacte un modelo local de **Ollama**, o prepara el prompt para copiarlo y pegarlo en cualquier IA; la respuesta se convierte en un proyecto completo (escenas, iconos, narración de cada escena).
- **Shorts de YouTube**: una casilla en el asistente de IA produce un vídeo vertical de menos de un minuto, con un guion adaptado al formato (gancho inmediato, ritmo rápido) y ajustes específicos: un ritmo “short” sin tiempos muertos, cortes secos, el modelo **Gancho** (la frase impactante aparece de golpe y luego se resalta), y una maquetación que se mantiene dentro de la zona que la interfaz de YouTube no cubre.
- **Subtítulos incrustados**: la narración se muestra en grupos de palabras, opcionalmente al estilo “karaoke” (la palabra pronunciada cambia de color); junto al vídeo se escribe un archivo `.srt`.
- **Mezcla de sonido cuidada**: música atenuada bajo la voz, nivel normalizado a −14 LUFS (la referencia de YouTube).
- **Listo para publicar**: miniatura en un clic (PNG, 1280 × 720 o 1080 × 1920) y una ficha de publicación escrita junto al MP4: títulos sugeridos por la IA, descripción, capítulos con marcas de tiempo, hashtags, un comentario para fijar, ganchos alternativos para probar.
- **Ilustraciones a medida** (opcional): **una imagen dibujada por cada escena y adjuntada automáticamente**, por **ChatGPT** (con su suscripción, sin clave de API) o por **ComfyUI en local** (Z-Image Turbo o FLUX.2 Klein, en su tarjeta gráfica, sin suscripción); o un prompt para copiarlo y pegarlo en ChatGPT, en lotes de 10, cuyo zip se carga después.
- **Voz en off integrada con Qwen3-TTS**: las narraciones las lee su voz clonada (o una voz predefinida) y después se adjuntan automáticamente a las escenas.
- **Escenas predefinidas**: título de capítulo, lista, pasos unidos por flechas, comparación, cifra clave, cita, fin del vídeo. Solo hay que rellenar el texto.
- **Imágenes vectoriales (SVG)**: la mano sigue exactamente cada trazado del archivo y luego aparecen los colores (rellenos planos y degradados simplificados).
- **Personajes modulares** ([Open Peeps](https://openpeeps.com), dominio público): la expresión, el peinado, la barba, las gafas, la piel y la ropa se describen con palabras clave en francés (`personne:femme,pensive,lunettes`); estas palabras clave conservan su grafía francesa en todos los idiomas de la interfaz. Un mismo personaje mantiene su aspecto de una escena a otra; solo cambia la expresión.
- **Composiciones**: `clipart:maison+piece`, `clipart:telephone-portable+non`… un elemento visual más otro, o más una insignia (ok, no, atención, pregunta, sube, baja…).
- **Diagramas a partir de datos reales**: gráfico de barras, proporción en pictogramas (“1 de 4”), línea de tiempo.
- **Más de 1.200 cliparts en color** (animales, objetos, comida, lugares, oficios, emociones…): la mano dibuja sus contornos y luego aparecen los colores.
- **4.800 iconos de línea** además, para las ideas abstractas. La búsqueda funciona en inglés o en francés en ambas bibliotecas.
- **Imágenes corrientes**: cualquier imagen (PNG, JPG…) se convierte en trazos, se dibuja en un orden natural y luego se colorea, si así lo desea.
- **Texto desfilante**: en el asistente de IA, la casilla **Texto desfilante (sin IA)** convierte un texto de cualquier longitud en escenas que lo muestran en grande y lo desplazan mientras la voz en off lo lee (pasajes de unos 30 segundos, sin cortar nunca una frase). La misma casilla existe para cada escena.
- **Texto manuscrito**: los títulos y los pies de imagen se escriben de izquierda a derecha con una tipografía manuscrita (incluida, libre de derechos) o con la suya.
- **Voz en off por escena**: la duración del dibujo se ajusta automáticamente a la voz. Ideal con voces generadas por síntesis de voz.
- **Música de fondo** en bucle, con volumen ajustable y fundidos de entrada y de salida.
- **Formatos**: 1080p, 720p, 4K, Shorts verticales (1080 × 1920) y cuadrado.
- **Transiciones** entre escenas: barrido, fundido o corte.
- **Mano derecha, mano izquierda o su propia mano** (PNG recortado).
- **Importación de un plan de texto**: todo el guion del vídeo se convierte en escenas en un clic.
- **Vista previa** fija instantánea y una vista previa animada rápida de cada escena.
- **Inglés, francés o español**: la interfaz se inicia en el idioma de su sistema y los vídeos siguen el idioma de cada proyecto.
- 100 % local: nada se envía por Internet.

![Interfaz](docs/interface_es.png)

## Instalación (Windows, un clic)

1. Descargue el proyecto (botón verde **Code → Download ZIP**) y descomprímalo, o clónelo.
2. Haga doble clic en **`install.bat`** (los scripts de Windows conservan sus nombres y mensajes en francés).

El script instala Python 3.12 si falta (mediante `winget`), crea un entorno aislado `.venv`, instala las dependencias (ffmpeg incluido) y coloca un acceso directo de **Whiteboard Studio** en el Escritorio y en el menú Inicio.

Por último, si usted acepta, comprueba las dos herramientas que permiten usar **sus suscripciones de Claude y ChatGPT sin clave de API** (paso 5, opcional):

| Herramienta | Para qué sirve | Si falta | Si no hay sesión iniciada |
|---|---|---|---|
| **Claude Code** | redactar el guion | propone instalarlo (instalador oficial) | lo abre para que elija la conexión con su cuenta de Claude y luego escriba `/exit` |
| **Codex** (ChatGPT) | dibujar las ilustraciones | propone instalarlo (`npm`, y Node.js mediante `winget` si hace falta) | ejecuta `codex login` (inicio de sesión en ChatGPT desde el navegador) |

Cada comprobación puede repetirse en cualquier momento: vuelva a ejecutar `install.bat`, o **Ajustes de IA y voz… → Claude y ChatGPT (suscripción) → Comprobar**.

El paso 6, también opcional, prepara **ComfyUI** para dibujar las ilustraciones en local:

- un ComfyUI ya presente (el de Film Studio, por ejemplo) se detecta y se propone: sus modelos se comparten y no se descarga nada dos veces; si no, se descarga y descomprime la versión portátil oficial para tarjetas NVIDIA (7-Zip se instala mediante `winget` si hace falta);
- los modelos se proponen uno por uno, con su tamaño: **Z-Image Turbo** (imágenes, 21 GB, recomendado), **FLUX.2 Klein 4B** (imágenes, 8 GB más, codificador de texto compartido) y **LTX-2.5** (vídeo con sonido, 40 GB, para una futura función de vídeo); LTX-2.5 exige aceptar su licencia en Hugging Face y un token de lectura;
- las descargas interrumpidas **se reanudan** donde se detuvieron: basta con volver a ejecutar `install.bat`, o `.venv\Scripts\python -m whiteboard comfyui install`.

Luego inicie la aplicación con el acceso directo o con **`lancer.bat`**.

> No requiere permisos de administrador. Para desinstalar, elimine la carpeta y los accesos directos.

### macOS / Linux

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m whiteboard
```

Con [uv](https://docs.astral.sh/uv/) no hay entorno que gestionar: `uv run python -m whiteboard` lo crea e instala las dependencias la primera vez.

En Linux, Tkinter se instala aparte si hace falta (`sudo apt install python3-tk`).

## Uso

**Idioma de la interfaz.** Whiteboard Studio está disponible en inglés, francés y español. La interfaz se inicia en el idioma de su sistema; para elegir otro, abra **Ajustes de IA y voz… → Idioma** (el nuevo idioma se usa la próxima vez que se inicie la aplicación). En la línea de comandos, todos los subcomandos aceptan `--lang en`, `fr` o `es`.

1. Haga clic en **Demo** para ver un ejemplo completo, o empiece con un proyecto vacío.
2. **+ Añadir ▾** ofrece las escenas predefinidas, ya rellenas con un ejemplo. El **Modelo** de una escena existente también puede cambiarse en cualquier momento.
3. Para cada escena: un título, un elemento visual (archivo o icono), un texto y, opcionalmente, una voz en off.
4. **Vista previa animada** produce un clip en baja definición en unos segundos.
5. **Exportar el vídeo…** produce el MP4 final.

Un proyecto de introducción listo para renderizar, que presenta la propia aplicación, se incluye en `examples/` en español, inglés y francés: `uv run python -m whiteboard render examples/intro_es.json`.

El proyecto se guarda como `.json`. Las rutas de las imágenes y de los sonidos se guardan relativas al proyecto: mantenga todo en una misma carpeta para moverlo fácilmente.

**Idioma del proyecto: los vídeos lo siguen.** Los textos que la aplicación escribe en un vídeo (muestras de las escenas predefinidas, tarjeta final, ficha de publicación, prompts de la IA y, por defecto, la voz en off) siguen el idioma del *proyecto*, no el de la interfaz. Un proyecto nuevo toma el idioma de la interfaz; uno existente conserva el suyo (francés para los proyectos creados antes), y `--lang` nunca cambia cómo se renderiza un proyecto existente: así, una interfaz en inglés puede abrir, editar y previsualizar un proyecto francés sin cambiar una palabra del vídeo. Para cambiarlo, use la lista **Idioma del proyecto**, junto a *Ritmo* en la ventana principal. Las cifras siguen el mismo idioma: `1 200` y `3,5` en un proyecto francés, `1,200` y `3.5` en uno inglés, `1.200` y `3,5` en uno español.

### Del texto al vídeo con una IA

1. **Asistente IA…**: pegue su texto (artículo, guion, notas), indique la duración objetivo y el tono.
2. Tres posibilidades:
   - **Generar con Claude (suscripción)**: Claude Code, conectado a su suscripción de Claude, escribe la respuesta directamente (de uno a tres minutos). Por lo general es el mejor desglose, sin copiar y pegar y sin clave de API;
   - **Ollama → Generar**: su modelo local escribe la respuesta, en continuo en la ventana (nada sale de su equipo);
   - **Copiar el prompt** y pegarlo en otra IA (ChatGPT, Mistral…), luego copiar su respuesta completa y hacer clic en **Pegar**.
3. **Crear las escenas**. Si la casilla **voz en off**, junto a “luego, todo solo:”, está marcada (por defecto; la elección se recuerda), las voces en off empiezan enseguida, sin otro clic; si Qwen3-TTS aún no está configurado, la aplicación lo indica y no inicia nada.

![Asistente IA](docs/assistant_es.png)

Marque **Short (vertical, < 1 min)** para un Short de YouTube: la duración objetivo pasa a 45 segundos, el prompt añade reglas propias del formato (un gancho desde el primer segundo con el modelo “Gancho”, un bucle abierto que se resuelve al final del vídeo, de 5 a 8 escenas, narraciones de 8 a 25 palabras, pocos elementos por escena para la pantalla estrecha, un final relámpago con una pregunta que invita a comentar), y el proyecto recibe los ajustes del Short (más abajo). Tras la creación, la aplicación muestra la duración estimada y avisa si supera el minuto.

El prompt se escribe en el idioma del proyecto al que se añadirán las escenas (el proyecto abierto, o el idioma de la interfaz si es nuevo). La IA también devuelve un bloque de **publicación** (títulos para YouTube, descripción, hashtags, texto de la miniatura, comentario para fijar, variantes del gancho) que se conserva en el proyecto: véase “Publicar”.

### Todo automático, del texto al vídeo

En el **Asistente IA**, pegue su texto y haga clic en **▶ Automatizar todo**: Claude (o, en su defecto, el modelo de Ollama elegido) escribe el guion, se crean las escenas y luego las etapas marcadas en la parte inferior de la ventana se encadenan sin ninguna pregunta, **luego, todo solo: ilustraciones, voz en off, vídeo**. Las ilustraciones las dibuja ChatGPT, o ComfyUI si la casilla **Usar ComfyUI (local)** está marcada; el vídeo se exporta con su miniatura, sus subtítulos y su ficha de publicación.

Un proyecto que nunca se ha guardado se almacena aparte en `Documents\Whiteboard Studio\<fecha>-<título>\`. El progreso se muestra en la parte inferior de la ventana principal; **Cancelar** detiene la operación al terminar la etapa en curso. Una etapa imposible (voz en off sin configurar, ComfyUI ausente…) se salta y se señala en el resumen final, que propone abrir el vídeo. Las mismas casillas sirven para el botón **Crear las escenas** cuando usted mismo pega la respuesta de una IA.

En la línea de comandos: `.venv\Scripts\python -m whiteboard auto article.txt` (opciones `--short`, `--duration`, `--writer ollama` para que Ollama escriba el guion, `--engine comfyui`, `--skip illustrations,video`).

### Shorts que frenan el pulgar

En un teléfono, cada segundo sin nada nuevo en pantalla hace que los espectadores pasen al siguiente vídeo. Los ajustes de un Short (botón **Preparar un Short** en la ventana principal, automáticos desde el asistente de IA, o `python -m whiteboard short project.json`):

- **Ritmo “Short”** (lista *Ritmo*): la mano llega al primer trazo en 0,1 s, no sale de la pantalla entre dos escenas (salta al trazo siguiente), los colores aparecen en 0,3 s, el dibujo es rápido al principio (el elemento visual se reconoce de inmediato), la pausa final nunca supera el segundo y un zoom lento evita la imagen congelada. En un Short de 7 escenas, son unos quince segundos de tiempo muerto menos.
- **Cortes secos**: cualquier transición es tiempo muerto en una pantalla estrecha.
- **Modelo “Gancho (Short)”**: la frase impactante se puede leer desde el primer fotograma (efecto sello) y luego la mano pasa un subrayado de resaltador por debajo y dibuja el elemento visual. Un título dibujado letra a letra solo se puede leer a los dos o tres segundos: demasiado tarde.
- **Zona segura 9:16**: la interfaz de YouTube cubre la parte inferior de la pantalla (título, canal, descripción) y una columna a la derecha (me gusta, comentarios, compartir). En formato vertical, todas las maquetaciones permanecen dentro de la zona visible, y se reserva una banda para los subtítulos justo encima de la interfaz.
- **Final relámpago**: en ritmo short, la escena “Fin del vídeo” sin acciones muestra una sola invitación a comentar. El Short se reproduce en bucle: un final corto relanza el principio.

### Subtítulos incrustados

Muchos Shorts se ven sin sonido. Lista **Subtítulos**: *Simple (grupos de palabras)* o *Karaoke (palabra en color)*. Los subtítulos siguen la voz en off de la escena: con una voz generada por Qwen3-TTS, el minutado palabra por palabra (proporcional a la longitud de las palabras, con una respiración después de la puntuación) encaja con la dicción. Sin voz en off, rellenan la duración de la escena. En la exportación completa, junto al MP4 se escribe un archivo **`.srt`** (YouTube también lo indexa).

### Mezcla de sonido

Dos casillas junto al volumen de la música:

- **Música atenuada bajo la voz** (*ducking*): la música baja en cuanto habla la voz y vuelve a subir después. Por eso puede subirla al 25-30 % sin que resulte molesta.
- **Nivel normalizado (−14 LUFS)**: el nivel al que YouTube lleva los vídeos; sin él, un Short suele salir más bajo que sus vecinos en el feed.

El vídeo se codifica en dos pasadas (los fotogramas y luego la mezcla de audio sin recodificar): estas opciones no ralentizan el renderizado.

### Publicar

- **Exportar la miniatura (PNG)…**: la escena más elocuente (una cifra, un personaje, el gancho…) o la escena seleccionada, con un texto muy corto sobre bandas amarillas, en 1280 × 720 (o 1080 × 1920 para un Short). El texto sugerido es el de la IA (`texte_miniature`).
- **Ficha de publicación**: títulos, descripción, hashtags, comentario para fijar, ganchos alternativos. En cada exportación completa, la ficha `<nombre-del-vídeo>_publication.txt` se escribe junto al MP4, con los **capítulos con marcas de tiempo** (escenas “Título de capítulo”) para pegar en la descripción. Sus encabezados siguen el idioma del proyecto.
- Para probar varios ganchos, `render --scenes 1` renderiza solo la primera escena: cambie su título por una de las variantes y compare.

La IA divide el texto en escenas y actúa como el **director**: el prompt le enseña a elegir el modelo adecuado (un gráfico en cuanto hay cifras comparables, una línea de tiempo para fechas, un personaje para plantear una pregunta o mostrar una emoción…), a componer los elementos visuales y a mantener los mismos personajes de una escena a otra. También escribe la **narración** de cada escena (el texto de la voz en off, distinto de las palabras clave que se muestran). En todos los idiomas, el prompt le indica que los nombres de los elementos visuales (`clipart:…`, `icone:…`, `personne:…`) permanecen en francés; solo los títulos, los textos y las narraciones se escriben en el idioma del proyecto. La importación es tolerante: un bloque ```` ```json ````, una coma de más, un modelo mal escrito o un icono inexistente se corrigen automáticamente, y se muestra la lista de correcciones. Sin voz en off, la duración de cada escena se estima a partir de la longitud de su narración.

#### Ilustraciones a medida con una IA de imágenes (opcional)

Los cliparts cubren la mayoría de las necesidades, pero una escena concreta (“la sala de los Toros de Lascaux”) a veces merece su propia imagen. ChatGPT, por ejemplo, puede generar una serie de imágenes y devolverlas en un zip. Para ello, la aplicación usa **dos prompts distintos**: el primero escribe el guion; el segundo (`whiteboard/assets/prompt_illustrations.md`, editable) convierte la IA de imágenes en ilustradora del vídeo.

Todo ocurre en el **Asistente IA**, paso 4, una vez creadas las escenas.

**Automáticamente, con su suscripción de ChatGPT**: haga clic en **Dibujar con ChatGPT (suscripción)**. Por cada escena “Imagen y texto” o “Título de capítulo” que aún no tenga ilustración, la aplicación entrega a Codex un prompt de una sola imagen (el mismo contenido y estilo que abajo); Codex la dibuja con ChatGPT Images y la guarda, y luego la aplicación la almacena y la adjunta a su escena. Cuente con un minuto aproximadamente por imagen; el botón se convierte en **Detener el dibujo** (las imágenes ya hechas se conservan). Si una imagen falla, las siguientes se intentan igualmente; si Codex no tiene sesión iniciada o se alcanza el límite de la suscripción, la aplicación se detiene y lo indica. La generación de imágenes agota rápidamente la cuota de Codex: para un vídeo largo, hágalo en varias tandas o termine copiando y pegando.

**En local, con ComfyUI**: marque **Usar ComfyUI (local)** junto al botón, que se convierte en **Dibujar con ComfyUI (local)** (sin marcar, es ChatGPT, como antes; la elección se recuerda). La aplicación inicia ComfyUI (si no está ya en ejecución), le envía un workflow por imagen, recupera las imágenes y las adjunta, y después detiene ComfyUI para devolver la tarjeta gráfica a Qwen3-TTS. Antes de iniciar ComfyUI, una sola petición a **Claude** (suscripción) o a **Ollama** escribe, en inglés, la descripción de la mejor imagen para cada escena (a partir del texto, la voz en off y la idea impuesta); el estilo whiteboard se añade a cada prompt. Sin redactor, o si falla, el prompt recurre a la idea impuesta y, si no, al título y a la voz en off. Una vez cargado el modelo, cuente con unos segundos por imagen con Z-Image Turbo.

**Ajustes de IA y voz… → ComfyUI (imágenes locales)**: la misma casilla, la carpeta de ComfyUI (botones **Detectar** y **Comprobar**), su Python (vacío = búsqueda automática: `python_embeded`, entornos `venv`/`.venv` junto a él, el Python indicado por un lanzador `.bat`, o el entorno de una aplicación vecina que contenga ComfyUI), el modelo (Z-Image Turbo, FLUX.2 Klein o **su propio workflow** exportado mediante *Workflow › Export (API)*, con `{PROMPT}` en el campo del prompt y, si hace falta, `{LARGEUR}`, `{HAUTEUR}`, `{GRAINE}`), quién escribe los prompts, el tamaño de las imágenes, el número de pasos, el estilo (en inglés), las opciones de inicio (`--lowvram`…) y la detención de ComfyUI después de las imágenes. El registro de ComfyUI está en `%APPDATA%\WhiteboardStudio\comfyui.log`.

**Por copiar y pegar**:

1. **Copiar el prompt de las ilustraciones**: la aplicación prepara un prompt por lote de 10 imágenes como máximo, para las escenas “Imagen y texto” y “Título de capítulo”. Para cada imagen indica el tema del vídeo, el texto en pantalla y la voz en off de la escena, un estilo común adecuado a la pizarra blanca (trazos negros limpios, colores planos, fondo blanco, sin texto) y un nombre de archivo impuesto (`illus_01.png`…). Si hay varios lotes, elija el siguiente en la lista.
2. Péguelo en ChatGPT, que diseña y genera las imágenes y luego propone un zip.
3. **Cargar los zip…** (varios a la vez si hace falta): las imágenes se guardan en `<nombre-del-proyecto>_illustrations/` y se adjuntan a su escena, aunque haya reordenado las escenas mientras tanto. Una imagen con un nombre inesperado se adjunta en orden y se señala; también se aceptan imágenes sueltas.

**Elegir las escenas…** (o **Ilustraciones a medida (ChatGPT, ComfyUI)…** en la ventana principal) abre la versión detallada: marque otras escenas (listas, cifras clave), imponga una idea de imagen para una escena, cambie el tema o el estilo, vea el prompt antes de copiarlo, **Dibujar** las escenas marcadas con ChatGPT o ComfyUI (solo las que aún no tienen imagen, o todas para rehacerlas) y **Volver a los visuales originales**.

![Ilustraciones](docs/illustrations_es.png)

#### Voz en off con Qwen3-TTS

Whiteboard Studio controla [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) instalado en **su propio entorno Python** (PyTorch, CUDA…): no se añade nada pesado a la aplicación.

1. **Ajustes de IA y voz… → Qwen3-TTS (voz en off)**: indique el `python.exe` de ese entorno (por ejemplo `D:\ai\qwen3-tts\qwen_env\Scripts\python.exe`) y luego **Comprobar**.
2. Elija el modelo. Con un modelo **Base** (clonación), dé un extracto de 10 a 20 segundos de la voz a clonar y, a ser posible, su transcripción exacta. Con un modelo **CustomVoice**, elija un locutor predefinido.
3. **Probar la voz** y, después, en la ventana principal, **Generar las voces en off (Qwen3-TTS)** para todo el proyecto, o **Generar** para la escena seleccionada (▶ para escuchar).

El idioma de la voz en off sigue por defecto el del proyecto; la lista *Idioma* de estos ajustes empieza por **Idioma del proyecto**, y elegir un idioma allí lo impone para todos los proyectos. La aplicación le avisa, en los ajustes, cuando el idioma de la voz en off difiere del del proyecto abierto.

Los archivos se guardan en `<nombre-del-proyecto>_voix/01.wav`, `02.wav`… y se adjuntan a las escenas; la duración del dibujo sigue entonces la voz.

Para ir rápido:

- **varias frases a la vez**: la tarjeta gráfica genera las narraciones por lotes (4 por defecto, ajustable), agrupando frases de longitud parecida; si falta memoria de vídeo, los lotes se reducen solos;
- **modelo siempre cargado**: Qwen3-TTS permanece abierto entre dos generaciones (5 minutos por defecto, ajustable; **Liberar ahora** lo cierra), de modo que regenerar una escena es casi inmediato;
- **solo las voces que hay que rehacer**: cada voz conserva una huella de su narración y de los ajustes de voz; **Generar las voces en off** solo procesa las escenas nuevas o modificadas. El botón **Generar** de una escena siempre la rehace;
- la barra de estado muestra la velocidad obtenida (“×12 tiempo real”);
- el modelo 0.6B es aproximadamente dos veces más rápido que el 1.7B, con una voz algo menos natural. Con la opción **Liberar la memoria de vídeo tras la respuesta** (Ollama), el modelo de redacción se descarga en cuanto se recibe su respuesta, para dejar la tarjeta gráfica a la síntesis de voz.

#### Claude y ChatGPT con su suscripción (sin clave de API)

Whiteboard Studio no se comunica directamente con los servidores de Claude ni de OpenAI: lanza las **herramientas oficiales de línea de comandos**, conectadas a su cuenta, exactamente igual que si las usara en un terminal.

- **Claude Code** (`claude -p`) recibe el prompt del guion en una carpeta vacía y devuelve la respuesta. Este uso está cubierto por su suscripción de Claude (crédito mensual “Agent SDK” incluido, según las condiciones vigentes de Anthropic), sin facturación por uso.
- **Codex** (`codex exec`, con la herramienta `$imagegen`) dibuja cada ilustración en una carpeta de trabajo temporal. Este uso cuenta para los límites de Codex de su suscripción de ChatGPT.

Las variables `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` y `CODEX_API_KEY` se **eliminan** del entorno de estas dos herramientas: aunque haya una clave de API en su equipo, es la suscripción la que se usa. (Si Codex había iniciado sesión con una clave de API, la comprobación lo indica: `codex logout` y luego `codex login`.)

**Ajustes de IA y voz… → Claude y ChatGPT (suscripción)**: rutas de los programas (vacío = búsqueda automática, incluso en `%USERPROFILE%\.local\bin` y `%APPDATA%\npm`), modelo de Claude (`sonnet`, `opus`, `haiku`; vacío = el de Claude Code), opciones de `codex exec` (avanzado) y un botón **Comprobar** para cada uno.

Cada usuario del repositorio inicia sesión con su propia cuenta: no se comparte nada.

#### Ollama

**Ajustes de IA y voz… → Ollama (redacción de escenas)**: dirección (`http://localhost:11434` por defecto), modelo, tamaño del contexto (32768 recomendado), temperatura. La opción **Sin fase de reflexión (/no_think)** envía `/no_think`: más rápido y, a menudo, mejor redactando con los modelos Qwen3. La respuesta se solicita en formato JSON.

#### Otra herramienta de síntesis de voz

1. **Exportar las narraciones (01.txt…)** escribe `01.txt`, `02.txt`… (uno por escena) y `script_complet.txt`.
2. Genere las voces con su herramienta de síntesis de voz (o grábese usted mismo), conservando los números: `01.wav`, `02.wav`…
3. **Vincular una carpeta de voces en off…** adjunta cada archivo a su escena (el primer número del nombre del archivo da el número de escena); la duración del dibujo se ajusta entonces a la voz.

El prompt es editable. `whiteboard/assets/prompt_video.md` es el francés; `prompt_video.en.md` y `prompt_video.es.md` son el inglés y el español. Cada idioma de proyecto usa su propio archivo, escrito en ese idioma para que la IA responda también en él, con los mismos marcadores y la misma instrucción de mantener los nombres de los elementos visuales en francés.

### Escenas predefinidas

| Modelo | Título | Texto |
|---|---|---|
| Imagen y texto | título arriba | pie de foto bajo el elemento visual |
| Título de capítulo | gran título subrayado | subtítulo |
| Gancho (Short) | la frase impactante, mostrada de inmediato y luego resaltada | una aclaración breve (opcional) |
| Lista con viñetas | título de la lista | un punto por línea (marca de verificación o icono) |
| Pasos conectados | título del proceso | un paso por línea, unidos por flechas |
| Comparación | título | una columna por línea (2 o 3), “VS” entre dos columnas |
| Cifra clave | la cifra, rodeada de un círculo | su pie |
| Cita | el autor | la cita |
| Gráfico de barras | título | una barra por línea: `Etiqueta: valor` |
| Proporción en pictogramas | “1 de 4” o “25 %” | lo que representa |
| Línea de tiempo | título | una fecha por línea: `[visual] Fecha: evento` |
| Personaje que habla | título (opcional) | contenido del bocadillo (texto, o `[visual]` y luego texto); el elemento visual es el personaje |
| Fin del vídeo | mensaje de cierre | acciones (por defecto: Suscríbete, Me gusta, Comenta, como cliparts) |

En el texto de los modelos, un elemento visual puede preceder a cada línea entre corchetes. Los nombres de los cliparts y de los personajes permanecen en francés en todos los idiomas; los iconos usan su nombre en inglés:

```text
[clipart:ampoule] La idea
[tools] La fabricación
[C:/Mis imágenes/cohete.svg] El lanzamiento
```

El botón **Insertar un elemento visual…** escribe este código por usted en la línea del cursor. Todas las maquetaciones se adaptan al formato vertical (Shorts).

### Personajes

![Personajes](docs/personnages_es.png)

Pestaña **Personajes** de la Biblioteca: elija género, expresión, peinado, barba, accesorio, piel y color del torso, o escriba `personne:` seguido de palabras clave en francés, en cualquier orden (las listas muestran sus etiquetas en el idioma de la interfaz, pero escriben la palabra clave francesa en el proyecto):

```text
personne:femme,pensive,lunettes
personne:homme,inquiet,barbe,bleu
personne:age,explique,cheveux blancs
```

Expresiones comprendidas: content, heureux, rieur, calme, pensif, explique, concentre, surpris, inquiet, triste, effraye, en colere, fatigue, mefiant, amoureux, deborde, malicieux (los acentos son opcionales). Lo que no se especifica se dibuja al azar, siempre de la misma manera: `personne:femme,lunettes,bleu,triste` y luego `personne:femme,lunettes,bleu,heureuse` muestran la misma persona. En el modelo **Personaje que habla**, un personaje `pensif` (pensativo) tiene un bocadillo de pensamiento.

### Composiciones e insignias

Un `+` añade un segundo elemento en una esquina del primero: otro elemento visual en pequeño (`clipart:ordinateur-portable+cadenas-ferme`), o una insignia: `ok`, `non`, `attention`, `question`, `plus`, `moins`, `etoile`, `coeur`, `hausse`, `baisse`. La lista **Insignia** de la Biblioteca lo añade por usted (sus etiquetas están traducidas; los nombres escritos en el proyecto permanecen en francés). Las composiciones funcionan en todas partes: el campo “Elemento visual”, las líneas de los modelos, los personajes (`personne:homme,inquiet+question`).

### Cliparts, iconos e imágenes vectoriales

![Biblioteca de visuales](docs/icones_es.png)

**Biblioteca…**, junto al campo “Elemento visual”, abre dos colecciones:

- **Cliparts en color**: más de 1.200 ilustraciones [Fluent Emoji](https://github.com/microsoft/fluentui-emoji) de Microsoft (estilo “Flat”, licencia MIT), nombradas y clasificadas en francés. La mano traza sus contornos (los trazos ocultos por una forma colocada encima no se dibujan) y luego aparecen los colores. En el modo “Solo dibujo al trazo”, permanecen como bocetos.
- **Iconos de línea**: 4.800 iconos de [Tabler](https://tabler.io/icons) (licencia MIT, sin los logotipos de marcas), ideales para las ideas abstractas. La búsqueda entiende sus nombres en inglés (“rocket”, “bulb”, “users”…) así como palabras francesas corrientes.

Ambas bibliotecas pueden buscarse en inglés o en francés, pero los nombres escritos en el proyecto no cambian: un clipart se escribe `[clipart:abeille] Etiqueta` (nombre francés) y un icono `[bulb] Etiqueta` (nombre en inglés). **Insertar un elemento visual…** escribe este código por usted.
- Un archivo **SVG** (Inkscape, Illustrator, Figma, bancos de vectores…) se dibuja trazo a trazo, en el orden del archivo, y luego se colorea. Los textos incrustados en el SVG y las imágenes de mapa de bits que contiene se ignoran; un degradado se sustituye por su color mediano.

### Consejos para un renderizado logrado

- **Los dibujos de línea sobre fondo blanco o transparente** dan el mejor efecto. Las fotos también funcionan, pero el boceto es más aproximado.
- El control deslizante **Detalles extraídos** ajusta la cantidad de trazos que se extraen de una imagen: bájelo si el dibujo está demasiado cargado.
- **Solo dibujo al trazo** conserva el aspecto de boceto; **Dibujo y luego colores** hace aparecer la imagen original al final.

### Importar un plan de texto

Escriba el guion en un archivo `.txt`:

```text
# Por qué el cielo es azul
La luz del sol contiene todos los colores.

# Dispersión
El aire dispersa el azul más que el rojo.
```

Cada línea que empieza por `#` crea una escena (el título); las líneas siguientes se convierten en su texto. Sin ningún `#`, cada párrafo se convierte en una escena. Solo queda añadir imágenes y voz en off.

### Voz en off

Añada un archivo de audio (WAV, MP3, M4A…) por escena. Con **Ajustar la duración de la escena a la voz en off** marcada, el dibujo ocupa el tiempo de la frase y la escena siguiente empieza justo después. Una costumbre eficaz: un archivo de audio por párrafo del guion, llamado `01.wav`, `02.wav`…

### Su propia mano

Elija **Imagen a medida…** en la lista *Mano* y proporcione un PNG transparente de una mano que sostiene un bolígrafo, con la punta dirigida hacia la esquina inferior izquierda (se detecta automáticamente). El brazo debe salir por la parte inferior o por el lado derecho de la imagen.

## Línea de comandos

Práctico para automatizar la producción. Los subcomandos y las opciones tienen un nombre en inglés, y el nombre francés sigue siendo válido como alias, de modo que ambas grafías funcionan y los scripts antiguos siguen ejecutándose:

- subcomandos: `render` (`rendu`), `outline` (`plan`), `import` (`ia`), `voice` (`voix`), `draw` (`dessiner`), `check-ai` (`verifier-ia`), `thumbnail` (`miniature`), `publish` (`publication`); `comfyui` conserva el mismo nombre, con las acciones `install`, `check`, `try` (`installer`, `verifier`, `essai`); los demás tienen el mismo nombre en ambos idiomas (`demo`, `prompt`, `narrations`, `ollama`, `claude`, `tts`, `illustrations`, `images`, `auto`, `short`);
- opciones: `--output` (`--sortie`), `--duration` (`--duree`), `--preview` (`--apercu`), `--no-extras` (`--sans-annexes`), `--thumbnail` (`--miniature`), `--tone` (`--ton`), `--model` (`--modele`), `--all` (`--toutes`), `--engine` (`--moteur`), `--skip` (`--sans`), `--token` (`--jeton`), `--as-default` (`--par-defaut`), `--no-test` (`--sans-essai`), `--tool` (`--outil`), `--subtitles` (`--sous-titres`), `--dir` (`--dossier`).

Las demás opciones se escriben igual en ambos idiomas (`--short`, `--scenes`, `--scene`, `--base`), así como `--writer` (`--redacteur`), `--models` (`--modeles`) y `--text` (`--texte`), que existen con nombre inglés y francés. Las abreviaturas ambiguas se rechazan; use los nombres completos de las opciones.

`--lang en|fr|es` fija el idioma de la interfaz (ayuda y mensajes incluidos) y el de los proyectos creados durante la ejecución. Todos los subcomandos lo aceptan, y también `python -m whiteboard` por sí solo: `python -m whiteboard --lang es` abre la interfaz en español.

```bash
# Construir el vídeo de un proyecto
.venv\Scripts\python -m whiteboard render my-project.json -o my-video.mp4

# Vista previa rápida (media resolución), solo las escenas 2 y 3
.venv\Scripts\python -m whiteboard render my-project.json --preview --scenes 2,3

# Crear un proyecto a partir de un plan de texto
.venv\Scripts\python -m whiteboard outline script.txt -o my-project.json

# Asistente IA en la línea de comandos
.venv\Scripts\python -m whiteboard prompt article.txt --duration 3 -o prompt.txt
.venv\Scripts\python -m whiteboard prompt article.txt --short -o prompt_short.txt   # Short vertical
.venv\Scripts\python -m whiteboard import ai_answer.txt -o my-project.json
.venv\Scripts\python -m whiteboard narrations my-project.json voice
.venv\Scripts\python -m whiteboard voice my-project.json voice

# Ilustraciones: prompts para ChatGPT y luego carga de los zip
.venv\Scripts\python -m whiteboard illustrations my-project.json -o prompts.txt
.venv\Scripts\python -m whiteboard images my-project.json illustrations_batch_1.zip illustrations_batch_2.zip

# Claude y ChatGPT con la suscripción (sin clave de API)
.venv\Scripts\python -m whiteboard check-ai                         # ¿instalado? ¿sesión iniciada?
.venv\Scripts\python -m whiteboard claude article.txt --duration 3 -o my-project.json
.venv\Scripts\python -m whiteboard draw my-project.json             # escenas aún sin ilustración
.venv\Scripts\python -m whiteboard draw my-project.json --scenes 2,5 --all

# ComfyUI en local
.venv\Scripts\python -m whiteboard comfyui install                  # ComfyUI y sus modelos (preguntas)
.venv\Scripts\python -m whiteboard comfyui install --models z-image-turbo,ltx-2.5 --token hf_xxx   # modelos que se descargarán
.venv\Scripts\python -m whiteboard comfyui check                    # carpeta, modelos presentes
.venv\Scripts\python -m whiteboard comfyui try                      # una imagen de prueba
.venv\Scripts\python -m whiteboard draw my-project.json --engine comfyui

# Todo automático: guion, ilustraciones, voz en off, vídeo
.venv\Scripts\python -m whiteboard auto article.txt --short

# Ollama y Qwen3-TTS (ajustes de la interfaz)
.venv\Scripts\python -m whiteboard ollama article.txt --duration 3 -o my-project.json
.venv\Scripts\python -m whiteboard tts my-project.json            # solo las voces en off nuevas o modificadas
.venv\Scripts\python -m whiteboard tts my-project.json --all       # todas

# Shorts y publicación
.venv\Scripts\python -m whiteboard short my-project.json                 # copia del proyecto en Short (vertical, ritmo, cortes, karaoke)
.venv\Scripts\python -m whiteboard render my-project.json --thumbnail    # vídeo + .srt + ficha de publicación + miniatura
.venv\Scripts\python -m whiteboard thumbnail my-project.json --text "3 errores" --scene 2   # texto de la miniatura
.venv\Scripts\python -m whiteboard publish my-project.json

# Crear el proyecto de demostración
.venv\Scripts\python -m whiteboard demo demo-folder

# Idioma de la interfaz para una ejecución (en, fr, es): ayuda, mensajes y proyectos nuevos
.venv\Scripts\python -m whiteboard demo demo-es --lang es
.venv\Scripts\python -m whiteboard --lang es
```

El formato de proyecto JSON es fácil de generar desde otro programa. Sus claves y valores conservan sus nombres en francés, de modo que los proyectos existentes siguen siendo válidos (`modele`: `libre`, `titre`, `accroche`, `liste`, `etapes`, `comparaison`, `chiffre`, `citation`, `graphique`, `proportion`, `chronologie`, `personnage`, `fin`; `image` también acepta `clipart:nombre` y `icone:nombre`; `rythme`: `normal` o `short`; `sous_titres`: `""`, `simple` o `karaoke`; `langue`: `en`, `fr` o `es`, el idioma de los textos del vídeo; `fr` cuando la clave está ausente, como en los proyectos antiguos):

```json
{
  "largeur": 1920, "hauteur": 1080, "fps": 30,
  "main": "droite", "transition": "glisser",
  "musique": "musique.mp3", "volume_musique": 0.12,
  "langue": "en",
  "rythme": "normal", "sous_titres": "karaoke",
  "ducking": true, "normaliser": true,
  "publication": {"titres_youtube": ["…"], "description": "…", "hashtags": ["#…"],
                  "texte_miniature": "…", "commentaire_epingle": "…"},
  "scenes": [
    {"modele": "libre", "titre": "Introduction", "image": "images/ampoule.png", "texte": "Una idea",
     "mode": "couleur", "duree_dessin": 6, "pause": 2,
     "narration": "Texto leído por la voz en off.",
     "audio": "voix/01.wav", "caler_sur_audio": true, "sensibilite": 50},
    {"modele": "etapes", "titre": "El proceso", "texte": "[bulb] Idea\n[rocket] Lanzamiento",
     "image": "", "audio": "voix/02.wav"}
  ]
}
```

## Publicar en GitHub

Haga doble clic en **`publier_github.bat`**. La primera vez instala Git y GitHub CLI si es necesario, inicia sesión en su cuenta de GitHub (en el navegador), crea el repositorio (público o privado, usted elige) y sube el contenido. Las siguientes veces simplemente sube sus cambios con un mensaje de versión.

Los vídeos (`*.mp4`) y el entorno `.venv` se excluyen del repositorio. Las pruebas automáticas se ejecutan en GitHub en cada subida (Windows y Linux).

## Cómo funciona

1. Una imagen corriente se convierte en un boceto (umbral adaptativo de OpenCV); un SVG o un icono se lee trazado a trazado.
2. El boceto se corta en celdas pequeñas; una ruta que sigue los trazos, bloque a bloque, yendo al más cercano, da el orden de dibujo. El texto, por su parte, se explora de izquierda a derecha.
3. En un dibujo vectorial, la punta del marcador sigue directamente los trazados del archivo.
4. Cada fotograma del vídeo revela los trazos siguientes y coloca la punta del marcador en el último.
5. Los fotogramas se envían directamente a ffmpeg (H.264); los subtítulos se incrustan por el camino.
6. Una segunda pasada de ffmpeg, sin recodificar el vídeo, mezcla la voz en off y la música (atenuada bajo la voz) y normaliza el nivel.

## Desarrollo

```bash
.venv\Scripts\pip install pytest
.venv\Scripts\python -m pytest
```

O, en cualquier sistema, con [uv](https://docs.astral.sh/uv/): `uv run --with pytest python -m pytest`.

| Archivo | Función |
|---|---|
| `whiteboard/traits.py` | extracción de la tinta y orden de dibujo |
| `whiteboard/vecteur.py` | lectura de SVG, biblioteca de iconos, trazado vectorial |
| `whiteboard/modeles.py` | escenas predefinidas y trazos a mano alzada |
| `whiteboard/illustrations.py` | prompts de imágenes (por lotes o uno por imagen), carga de los zip |
| `whiteboard/ia.py` | prompt, importación de la respuesta de la IA, narraciones y voces en off |
| `whiteboard/ollama.py` | cliente de Ollama (en continuo, JSON, sin reflexión) |
| `whiteboard/forfait.py` | Claude Code y Codex mediante la suscripción (guion, ilustraciones, comprobaciones) |
| `whiteboard/automatique.py` | piloto automático: texto → guion → ilustraciones → voz en off → vídeo |
| `whiteboard/comfyui.py` | ComfyUI en local: instalación, modelos, inicio y detención, workflows, ilustraciones |
| `whiteboard/tts.py`, `tts_worker.py` | control de Qwen3-TTS en su propio entorno |
| `whiteboard/config.py` | ajustes guardados (`%APPDATA%\WhiteboardStudio\config.json`) |
| `whiteboard/rendu.py` | maquetación (zona segura 9:16), ritmos, animación, exportación |
| `whiteboard/sous_titres.py` | división temporizada de la narración, incrustado y archivo .srt |
| `whiteboard/publication.py` | miniatura, ficha de publicación, capítulos |
| `whiteboard/main.py` | la mano que dibuja (generada por el programa) |
| `whiteboard/video.py` | ffmpeg: codificación y luego mezcla de audio (ducking, loudnorm) |
| `whiteboard/gui.py` | interfaz Tkinter |
| `whiteboard/projet.py` | formato de proyecto |
| `whiteboard/i18n.py` | núcleo de traducción (`tr()`, `tr_n()`), detección del idioma y ajuste |
| `whiteboard/locales/<lang>/*.json` | catálogos de traducción: un archivo JSON por módulo y por idioma (`fr`, `es`), con la cadena fuente en inglés como clave |

Para añadir un idioma, añada una carpeta `whiteboard/locales/<lang>/` con un archivo JSON por módulo (cadena fuente en inglés → traducción) y su nombre para mostrar en `LANGUES`, en `whiteboard/i18n.py`. Las cadenas que falten se muestran simplemente en inglés.

## Licencia

Código bajo licencia MIT. Tipografía *Patrick Hand* de Patrick Wagesreiter, bajo la SIL Open Font License 1.1. [Tabler Icons](https://tabler.io/icons) de Paweł Kuna, bajo licencia MIT (`whiteboard/assets/icones/LICENSE-Tabler.txt`). Personajes de [Open Peeps](https://openpeeps.com) de Pablo Stanley, en el dominio público (CC0), a través de [DiceBear](https://github.com/dicebear/dicebear) (`outils/construire_personnages.mjs`). Cliparts de [Fluent Emoji](https://github.com/microsoft/fluentui-emoji) de Microsoft, bajo licencia MIT, con los nombres en francés de las anotaciones CLDR de Unicode a través de [emojibase](https://emojibase.dev) (licencia MIT): véase `whiteboard/assets/cliparts/`. La biblioteca se reconstruye con `outils/construire_cliparts.py`. Todas las ilustraciones de demostración y la mano las dibuja el programa.
