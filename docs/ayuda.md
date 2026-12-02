### ¿Cómo funciona?

1. **Whisper** (de OpenAI, versión `faster-whisper`) escucha cada audio y lo transcribe en tu computador. La primera vez que usas un modelo se descarga (una sola vez).
2. El **vocabulario chileno** (barra lateral) se le entrega a Whisper como contexto previo; así reconoce mejor "cachai", "la pega", "caleta"… Agrega términos de tu tema (nombres de lugares, siglas, jerga).
3. Varios audios → **una tabla con una fila por audio** (o por frase), con la duración y la *confianza* de Whisper.
4. Opcional: el **corrector** revisa con un modelo de lenguaje y propone arreglos puntuales; tú decides.

### Todo queda registrado (`reg/`)

Cada transcripción, comparación o corrección deja dos archivos en `reg/<proyecto>/`, con la fecha y hora de inicio en el nombre: un `_meta.json` (modelo, versión exacta, parámetros, huella SHA-256 de cada audio) y un `_resultado.csv`. Los audios **no se copian** (solo su huella). Las transcripciones se escriben audio por audio: si algo se corta, lo hecho no se pierde.

### Reproducibilidad

Temperatura 0 (sin azar), búsqueda de haz 5 y filtro de silencios fijos: el mismo audio con el mismo modelo da la misma transcripción en el mismo computador. El registro anota el modelo, su versión (revisión de Hugging Face) y las versiones de las librerías.

### ¿Qué modelo de Whisper?

| Modelo | Tamaño | Sin tarjeta gráfica |
|---|---|---|
| tiny / base | 75 / 140 MB | muy rápido; se equivoca más |
| **small** | 460 MB | **recomendado**: buen equilibrio |
| medium / large-v3-turbo | ~1,5 GB | mejor, pero lento sin tarjeta gráfica |

Usa **🔬 Comparar modelos** con un audio tuyo para decidir.

### Consejos de grabación

Micrófono cerca, poco ruido de fondo, una persona hablando a la vez. Los audios de WhatsApp (.ogg/.opus) funcionan.

### ¿Y después?

Descarga el CSV y súbelo a **codificai** (herramienta hermana) para codificar las respuestas con un libro de códigos.

### Privacidad

Transcribir es 100% local. El corrector con Ollama también; con Claude u otros proveedores en la nube el **texto** (no el audio) sale del computador, y hay que confirmarlo. `reg/` contiene transcripciones de participantes: trátala como tus datos.
