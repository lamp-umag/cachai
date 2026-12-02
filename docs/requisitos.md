# Requisitos

Revisa tu computador con el lanzador, con `uv run cachai estado` o en **❓ Ayuda → Diagnóstico**.

| | Mínimo | Notas |
|---|---|---|
| Sistema | Windows 10/11, macOS 12+, Linux | |
| RAM | 4 GB (Whisper small) | `tiny`/`base` funcionan con 2 GB; `medium`/`large` piden 8 GB |
| Disco libre | 3 GB | Python + librerías (~1 GB) + un modelo de Whisper (75 MB - 1,6 GB) |
| Internet | Solo para instalar y para la primera descarga de cada modelo | Después funciona sin conexión |
| Tarjeta gráfica | No es necesaria | Con NVIDIA o Mac con chip Apple, los modelos grandes son razonables |

## Cuánto tarda

Sin tarjeta gráfica (Ryzen 7 5800U), Whisper `base` transcribe ~4 veces más rápido que la duración del audio y `small` ~1-2 veces. Una hora de entrevista con `small` ≈ 30-60 min. `medium`/`large` pueden tardar más que el propio audio.

## Corrector (opcional)

| Modo | Necesitas | Notas |
|---|---|---|
| Local | [Ollama](https://ollama.com/download) + `ollama pull qwen3:4b` (2,5 GB), 8+ GB de RAM | Conservador; a veces no detecta errores |
| Nube: Claude Code | Claude Code instalado y con sesión | Mejor criterio con modismos en nuestras pruebas. **El texto sale del computador.** |
| Nube: API | Clave de API | Ídem |
