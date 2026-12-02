"""Transcribir audio con Whisper, en tu computador.

Usa `faster-whisper`, que corre bien sin tarjeta gráfica. La primera vez que se
usa un modelo se descarga solo (tiny ~75 MB, base ~140 MB, small ~460 MB...).

Español de Chile: Whisper entiende bien el español "neutro" pero tropieza con
modismos. Un truco simple y muy efectivo es darle un **prompt inicial** con
vocabulario local: el modelo lo toma como contexto y transcribe esos términos
con más acierto. Puedes editarlo (`PROMPT_CHILENO`) según tu tema.

Reproducibilidad: temperatura 0 (sin muestreo aleatorio), búsqueda de haz 5 y
filtro de silencios fijos; el registro anota el modelo, su versión exacta
(revisión del repositorio de Hugging Face) y las versiones de las librerías.
"""
from __future__ import annotations

import hashlib
import platform
import sys
import time
from functools import lru_cache
from importlib import metadata
from pathlib import Path
from typing import Callable

import pandas as pd

MODELOS_WHISPER = {
    "tiny": "~75 MB. Muy rápido, se equivoca harto.",
    "base": "~140 MB. Rápido. Sirve para probar.",
    "small": "~460 MB. Recomendado sin tarjeta gráfica: buen equilibrio.",
    "medium": "~1,5 GB. Mejor, pero lento sin tarjeta gráfica.",
    "large-v3-turbo": "~1,6 GB. El mejor; lento sin tarjeta gráfica.",
}
MODELO_POR_DEFECTO = "small"

PROMPT_CHILENO = (
    "Entrevista en español de Chile. Ya po, cachai, al tiro, la pega, la plata, "
    "fome, bacán, harto, el pololo, la polola, la micro, el carrete, una luca, cuático."
)

EXTENSIONES_AUDIO = (".wav", ".mp3", ".m4a", ".ogg", ".opus", ".flac", ".webm", ".mp4", ".aac")

# Parámetros fijos para que la transcripción sea reproducible.
OPCIONES = {"temperatura": 0.0, "beam_size": 5, "vad_filter": True, "compute_type": "int8",
            "device": "cpu"}


def disponible() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


@lru_cache(maxsize=3)
def _cargar(modelo: str):
    from faster_whisper import WhisperModel
    return WhisperModel(modelo, device=OPCIONES["device"], compute_type=OPCIONES["compute_type"])


def revision_modelo(modelo: str) -> str | None:
    """Versión exacta (commit de Hugging Face) del modelo descargado, si se puede saber."""
    try:
        from faster_whisper.utils import _MODELS
        repo = _MODELS.get(modelo)
        if not repo:
            return None
        from huggingface_hub import scan_cache_dir
        for r in scan_cache_dir().repos:
            if r.repo_id == repo:
                return next(iter(r.revisions)).commit_hash
    except Exception:  # noqa: BLE001
        pass
    return None


def huella(audio) -> str:
    """SHA-256 del archivo de audio (identifica el audio sin guardarlo)."""
    if isinstance(audio, (str, Path)):
        return hashlib.sha256(Path(audio).read_bytes()).hexdigest()
    pos = audio.tell()
    audio.seek(0)
    h = hashlib.sha256(audio.read()).hexdigest()
    audio.seek(pos)
    return h


def transcribir(audio, modelo: str = MODELO_POR_DEFECTO, idioma: str | None = "es",
                prompt: str | None = PROMPT_CHILENO) -> dict:
    """Transcribe UN audio (ruta o archivo abierto).

    Devuelve {'texto', 'segmentos': [{'inicio','fin','texto'}], 'duracion', 'segundos', 'idioma',
    'prob_idioma'}.
    """
    t0 = time.monotonic()
    if hasattr(audio, "seek"):
        audio.seek(0)
    segs, info = _cargar(modelo).transcribe(
        audio, language=idioma or None, initial_prompt=prompt or None,
        vad_filter=OPCIONES["vad_filter"], beam_size=OPCIONES["beam_size"],
        temperature=OPCIONES["temperatura"],
    )
    segmentos = [{"inicio": round(s.start, 1), "fin": round(s.end, 1), "texto": s.text.strip(),
                  # confianza media del segmento (más negativo = menos seguro)
                  "confianza": round(s.avg_logprob, 2)} for s in segs]
    return {
        "texto": " ".join(s["texto"] for s in segmentos).strip(),
        "segmentos": segmentos,
        "duracion": round(info.duration, 1),
        "segundos": round(time.monotonic() - t0, 1),
        "idioma": info.language,
        "prob_idioma": round(info.language_probability, 2),
    }


def a_filas(nombre: str, r: dict, por_segmento: bool = False) -> pd.DataFrame:
    """Una fila por audio (por defecto) o una por segmento."""
    if por_segmento:
        return pd.DataFrame([{"archivo": nombre, "inicio": s["inicio"], "fin": s["fin"],
                              "texto": s["texto"], "confianza": s["confianza"]}
                             for s in r["segmentos"]])
    conf = [s["confianza"] for s in r["segmentos"]]
    return pd.DataFrame([{"archivo": nombre, "duracion_seg": r["duracion"], "texto": r["texto"],
                          "confianza_media": round(sum(conf) / len(conf), 2) if conf else None,
                          "segundos_proceso": r["segundos"]}])


def _version(paquete):
    try:
        return metadata.version(paquete)
    except metadata.PackageNotFoundError:
        return None


def meta_transcripcion(modelo: str, idioma, prompt, por_segmento: bool) -> dict:
    return {
        "tipo": "transcripcion",
        "modelo": {"nombre": modelo, "motor": "faster-whisper", "revision": revision_modelo(modelo),
                   "ubicacion": "local"},
        "parametros": {**OPCIONES, "idioma": idioma, "prompt_inicial": prompt},
        "opciones": {"por_segmento": por_segmento},
        "entorno": {"cachai": _version("cachai"), "python": sys.version.split()[0],
                    "sistema": f"{platform.system()} {platform.release()} ({platform.machine()})",
                    "faster_whisper": _version("faster-whisper"),
                    "ctranslate2": _version("ctranslate2")},
    }


def transcribir_archivos(archivos, modelo: str = MODELO_POR_DEFECTO, por_segmento: bool = False,
                         prompt: str | None = PROMPT_CHILENO, idioma: str | None = "es",
                         progreso: Callable[[int, int, str], None] | None = None,
                         registrar: bool = True, proyecto: str | None = None) -> pd.DataFrame:
    """Transcribe varios audios -> tabla (una fila por audio, o por segmento).

    `archivos`: rutas, o pares (nombre, archivo abierto). Con `registrar=True` la
    solicitud queda en reg/<proyecto>/ y el CSV se escribe audio por audio.
    El registro queda en `tabla.attrs["registro"]`.
    """
    from . import bitacora

    lista = [a if isinstance(a, tuple) else (Path(a).name, str(a)) for a in archivos]
    solicitud = bitacora.Solicitud("transcripcion", proyecto) if registrar else None
    meta = meta_transcripcion(modelo, idioma, prompt, por_segmento)
    meta["audios"] = []
    if solicitud is not None:
        solicitud.guardar_meta(meta)
    tablas = []
    t0 = time.time()
    try:
        for i, (nombre, fuente) in enumerate(lista):
            if progreso:
                progreso(i, len(lista), nombre)
            r = transcribir(fuente, modelo, idioma, prompt)
            filas = a_filas(nombre, r, por_segmento)
            tablas.append(filas)
            meta["audios"].append({"nombre": nombre, "sha256": huella(fuente),
                                   "duracion_seg": r["duracion"], "proceso_seg": r["segundos"],
                                   "idioma_detectado": r["idioma"]})
            if solicitud is not None:
                solicitud.agregar_filas(filas)
                solicitud.actualizar_meta(audios=meta["audios"],
                                          avance={"hechas": i + 1, "total": len(lista)})
        if progreso:
            progreso(len(lista), len(lista), "")
    except BaseException as e:
        if solicitud is not None:
            solicitud.terminar("interrumpida", error=f"{type(e).__name__}: {e}"[:300])
        raise
    tabla = pd.concat(tablas, ignore_index=True) if tablas else pd.DataFrame(columns=["archivo", "texto"])
    if solicitud is not None:
        solicitud.terminar(duracion_seg=round(time.time() - t0, 1))
        tabla.attrs["registro"] = solicitud.meta
        tabla.attrs["archivo_meta"] = str(solicitud.ruta_meta)
    else:
        tabla.attrs["registro"] = meta
    return tabla


def comparar_modelos(audio, modelos: list[str], prompt: str | None = PROMPT_CHILENO,
                     idioma: str | None = "es", nombre: str = "audio",
                     progreso: Callable[[int, int, str], None] | None = None,
                     registrar: bool = True, proyecto: str | None = None) -> pd.DataFrame:
    """El modo clásico de cachai: el MISMO audio con varios modelos, lado a lado.

    Devuelve una tabla (modelo, texto, segundos) para elegir cuál entiende mejor.
    """
    from . import bitacora
    solicitud = bitacora.Solicitud("comparacion", proyecto) if registrar else None
    filas = []
    for i, m in enumerate(modelos):
        if progreso:
            progreso(i, len(modelos), m)
        r = transcribir(audio, m, idioma, prompt)
        filas.append({"modelo": m, "texto": r["texto"], "segundos_proceso": r["segundos"],
                      "duracion_audio": r["duracion"], "revision": revision_modelo(m)})
    tabla = pd.DataFrame(filas)
    if solicitud is not None:
        solicitud.guardar_meta({"tipo": "comparacion", "audio": {"nombre": nombre, "sha256": huella(audio)},
                                "modelos": modelos, "parametros": {**OPCIONES, "idioma": idioma,
                                                                   "prompt_inicial": prompt},
                                "entorno": meta_transcripcion(modelos[0], idioma, prompt, False)["entorno"]})
        solicitud.guardar_resultado(tabla)
        solicitud.terminar()
    return tabla
