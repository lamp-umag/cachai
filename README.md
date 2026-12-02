# 🎙️ cachai

**Transcribir audios (entrevistas, grupos focales, respuestas de voz) con Whisper, en tu propio computador.**

- Subes **uno o muchos audios** (.m4a, .mp3, .wav, .ogg de WhatsApp…) o grabas con el micrófono → obtienes **una tabla con una fila por audio** (o por frase), lista para analizar o para codificar con [**codificai**](https://github.com/lamp-umag/codificai), la herramienta hermana.
- **Español de Chile**: a Whisper se le da vocabulario local ("cachai", "la pega", "caleta"…) para que lo reconozca mejor.
- **Corrector chileno (opcional)**: un modelo de lenguaje revisa las transcripciones y **propone** arreglos de palabras probablemente mal oídas. No reescribe, conserva la original y tú decides.
- **🔬 Comparar modelos**: el mismo audio con varios modelos de Whisper, lado a lado (el cachai original), para elegir el adecuado.
- **Todo queda registrado** en `reg/<proyecto>/` (qué se pidió, con qué modelo y versión, huella de cada audio, qué salió), o lo **exportas** a CSV/Excel.
- **Interfaz gráfica** (sin programar; cada pestaña muestra el código de Python equivalente) y **línea de comandos / Python**.

![Comparar modelos de Whisper con el mismo audio](docs/captura_comparar.png)

> 🔒 **La transcripción es 100% local**: los audios no salen de tu computador. El corrector también es local con Ollama; si eliges un proveedor en la nube (Claude, etc.), la interfaz te pide confirmación y el registro lo anota.

## Requisitos

4 GB de RAM y 3 GB de disco para el modelo recomendado (`small`); no hace falta tarjeta gráfica. Internet solo para instalar y para la primera descarga de cada modelo. El corrector local necesita además [Ollama](https://ollama.com/download) y ~8 GB de RAM. Detalle en **[docs/requisitos.md](docs/requisitos.md)**. El lanzador y `uv run cachai estado` revisan tu computador y te dicen qué falta.

## Instalación (2 pasos)

1. **Descarga este proyecto**: botón verde **`<> Code`** → **Download ZIP**, y descomprímelo. *(Con git: `git clone https://github.com/lamp-umag/cachai`.)*
2. **Ábrelo con doble clic** en el lanzador de tu sistema:

| Sistema | Qué hacer |
|---|---|
| **Windows** | **`Iniciar-Windows.bat`** (si aparece "Windows protegió su PC": *Más información* → *Ejecutar de todas formas*). |
| **Mac** | **`Iniciar-Mac.command`** (si no abre: clic derecho → **Abrir**). |
| **Linux** | En una terminal, en la carpeta: `./iniciar-linux.sh` |

La primera vez el lanzador instala [uv](https://docs.astral.sh/uv/) (que se encarga de Python y las librerías), revisa tu computador y abre la aplicación en el navegador. *(Opcional, para el corrector: instala [Ollama](https://ollama.com/download) y en una terminal `ollama pull qwen3:4b`.)*

## Uso con la interfaz

- **🎙️ Transcribir**: graba o sube audios, elige "una fila por audio" o "por frase", y presiona **Transcribir**. Puedes corregir a mano en la tabla y descargar CSV o Excel.
- **✍️ Corregir**: el corrector propone cambios ("cachay → cachai"). Revisa las columnas *cambios*, *descartados* y *dudas*, edita *texto_corregido* y descarga.
- **🔬 Comparar modelos**: un audio, varios Whisper, lado a lado, con el tiempo de cada uno.
- **🗂️ Historial**: todo lo hecho en el proyecto.

## Uso con código

```bash
uv run cachai estado                                          # ¿qué falta? ¿qué modelo conviene?
uv run cachai transcribir entrevistas/ --exportar transcripciones.csv   # una fila por audio
uv run cachai transcribir entrevistas/ --segmentos            # una fila por frase
uv run cachai transcribir entrevistas/ --corregir             # + corrector chileno (Ollama)
uv run cachai comparar entrevista1.m4a --modelos tiny base small
uv run cachai corregir transcripciones.csv --columna texto --contexto "entrevistas sobre estrés"
uv run cachai historial
```

```python
import cachai

tabla = cachai.transcribir_archivos(["e1.m4a", "e2.m4a"], modelo="small", proyecto="entrevistas")
tabla.to_csv("transcripciones.csv", index=False)

revisada = cachai.corregir_tabla(tabla, "texto", cachai.Cliente("qwen3:4b"),
                                 contexto="entrevistas a estudiantes sobre estrés")
print(revisada[["texto", "texto_corregido", "cambios", "dudas"]])
```

## El corrector chileno: cómo funciona y qué tan bien anda

Whisper a veces "oye" un chilenismo como una palabra parecida ("cachai" → "cachay", "caleta" → "galleta", "harto" → "arto"). El corrector le pide a un modelo de lenguaje **solo cambios puntuales**, con su motivo, y el programa aplica únicamente los que:
1. aparecen **tal cual** en la transcripción, y
2. **se parecen a lo oído** (un error de audición cambia pocas letras) o son confusiones típicas conocidas.

Todo lo demás queda en la columna *descartados*. La transcripción original se conserva siempre.

**Honestamente**: con audios de prueba transcritos a propósito con el modelo más chico (`tiny`) y sin vocabulario chileno, Claude Haiku (en la nube) arregló todos los errores. `qwen3:4b` (local) arregló "cachay → cachai" y "garsón → garzón" y no estropeó nada, pero se le escapó "arto → harto". Versiones anteriores del prompt hacían que los modelos locales cambiaran palabras correctas ("polola → pololo"); por eso existen las reglas y los filtros, y por eso **siempre hay que revisar**. Si la transcripción ya es buena (Whisper `small` con vocabulario chileno suele serlo), lo correcto es que el corrector no cambie nada.

## Registro (`reg/`)

```
reg/<proyecto>/
├── 2026-12-03-10-15-02_transcripcion_meta.json      ← modelo y versión, parámetros, huella de cada audio
├── 2026-12-03-10-15-02_transcripcion_resultado.csv  ← una fila por audio (se escribe audio por audio)
├── ..._correccion_…   ..._comparacion_…
```

Misma convención que codificai. Parámetros fijos para reproducibilidad: temperatura 0, búsqueda de haz 5, filtro de silencios. `reg/` contiene transcripciones de participantes: **no se sube a git** (está en `.gitignore`).

## Estructura

```
cachai/
├── Iniciar-Windows.bat · Iniciar-Mac.command · iniciar-linux.sh   ← lanzadores
├── iniciar.py         revisa el computador y abre la interfaz
├── app.py             interfaz gráfica (Streamlit)
├── cachai/
│   ├── transcripcion.py   Whisper: transcribir, tabla por audio/frase, comparar modelos
│   ├── corregir.py        corrector chileno (prompt, filtros, aplicación segura de cambios)
│   ├── bitacora.py        reg/: una solicitud = _meta.json + _resultado.csv
│   ├── llm.py · claude.py conexión con el modelo del corrector (Ollama, Claude, compatibles con OpenAI)
│   ├── diagnostico.py     requisitos y qué es realista en este computador
│   └── cli.py             comandos `uv run cachai …`
├── docs/              ayuda, requisitos, y la versión original (legado_*)
├── extras/omarchy/    lanzador como "web app" para Omarchy
└── tests/
```

**Historia**: cachai empezó como un comparador personal de modelos Whisper para dictado (la versión original está en `docs/legado_*` y en el primer commit). Esta versión lo convierte en una herramienta de transcripción para investigación.

## Licencia

MIT.
