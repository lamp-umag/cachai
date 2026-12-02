"""Diagnóstico: ¿qué tiene este computador, qué falta y qué modelo de Whisper es realista?

Lo usan el lanzador, `uv run cachai estado` y la pestaña de Ayuda. Cada revisión:
    {"area", "estado": "ok" | "aviso" | "falta" | "info", "detalle", "como"}
"""
from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import sys
from pathlib import Path

SISTEMA = platform.system()

# RAM total (GB) recomendada por modelo de Whisper, y si es razonable sin tarjeta gráfica
REQUISITOS_WHISPER = {
    "tiny": {"ram": 2, "cpu_ok": True},
    "base": {"ram": 2, "cpu_ok": True},
    "small": {"ram": 4, "cpu_ok": True},
    "medium": {"ram": 8, "cpu_ok": False},
    "large-v3-turbo": {"ram": 8, "cpu_ok": False},
}
INSTALAR_OLLAMA = {
    "Windows": "Descarga el instalador desde https://ollama.com/download y ejecútalo.",
    "Darwin": "Descarga Ollama desde https://ollama.com/download, arrástralo a Aplicaciones y ábrelo.",
    "Linux": "En una terminal: curl -fsSL https://ollama.com/install.sh | sh",
}


def ram_gb():
    """RAM total en GB (o None)."""
    try:
        if SISTEMA == "Linux":
            for linea in Path("/proc/meminfo").read_text().splitlines():
                if linea.startswith("MemTotal"):
                    return round(int(linea.split()[1]) / 1024 / 1024, 1)
        if SISTEMA == "Darwin":
            import subprocess
            return round(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True,
                                            text=True, timeout=5).stdout) / 1024 ** 3, 1)
        if SISTEMA == "Windows":
            import ctypes

            class E(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("t", ctypes.c_ulonglong), ("a", ctypes.c_ulonglong),
                            ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong),
                            ("x", ctypes.c_ulonglong)]
            e = E()
            e.dwLength = ctypes.sizeof(E)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e))
            return round(e.t / 1024 ** 3, 1)
    except Exception:  # noqa: BLE001
        pass
    return None


def gpu() -> bool:
    return shutil.which("nvidia-smi") is not None or (SISTEMA == "Darwin" and platform.machine() == "arm64")


def evaluar_whisper(modelo: str, ram: float | None = None) -> tuple[str, str]:
    req = REQUISITOS_WHISPER.get(modelo)
    ram = ram if ram is not None else ram_gb()
    if req is None:
        return "info", "Modelo sin referencia."
    if ram is not None and ram < req["ram"]:
        return "falta", f"Whisper {modelo} necesita ~{req['ram']} GB de RAM (hay {ram}). Usa 'base' o 'tiny'."
    if not req["cpu_ok"] and not gpu():
        return "aviso", (f"Whisper {modelo} sin tarjeta gráfica es lento (puede tardar más que el audio). "
                         "'small' suele bastar.")
    return "ok", f"Whisper {modelo}: adecuado para este computador."


def revisar(modelo_whisper: str = "small", cliente=None) -> list[dict]:
    r = []

    def add(area, estado, detalle, como=""):
        r.append({"area": area, "estado": estado, "detalle": detalle, "como": como})

    add("Sistema", "info", f"{SISTEMA} {platform.release()} ({platform.machine()}), Python {sys.version.split()[0]}")
    ram = ram_gb()
    if ram is not None:
        add("Memoria (RAM)", "ok" if ram >= 4 else "aviso", f"{ram} GB",
            "" if ram >= 4 else "Con menos de 4 GB usa Whisper 'tiny' o 'base'.")
    add("Procesador", "ok" if (os.cpu_count() or 0) >= 4 else "aviso", f"{os.cpu_count()} núcleos lógicos")
    add("Tarjeta gráfica", "ok" if gpu() else "info",
        "Detectada" if gpu() else "No detectada: se usa el procesador (funciona; más lento con modelos grandes).")
    try:
        libre = shutil.disk_usage(Path.cwd()).free / 1024 ** 3
        add("Disco libre", "ok" if libre >= 3 else "falta", f"{libre:.0f} GB",
            "" if libre >= 3 else "Libera espacio: ~3 GB (programas + modelo de Whisper).")
    except OSError:
        pass
    if importlib.util.find_spec("faster_whisper") is None:
        add("Whisper", "falta", "No instalado", "En la carpeta del proyecto: uv sync  (o usa el lanzador)")
    else:
        estado, msg = evaluar_whisper(modelo_whisper, ram)
        add("Whisper", estado, f"Instalado. {msg} Los modelos se descargan solos la primera vez "
            "(small ≈ 460 MB; necesita internet esa vez).")
    # corrector (opcional)
    if cliente is not None:
        if cliente.activo():
            add("Corrector (opcional)", "ok", f"{cliente.tipo}: disponible"
                + ("" if cliente.es_local else " · ⚠️ los textos salen del computador"))
        elif cliente.tipo == "ollama":
            add("Corrector (opcional)", "info",
                "Ollama no responde: el corrector no estará disponible (transcribir sí).",
                INSTALAR_OLLAMA[SISTEMA] + " Luego: ollama pull qwen3:4b")
        else:
            add("Corrector (opcional)", "info", f"{cliente.tipo} no disponible.")
    return r


SIMBOLO = {"ok": "✓", "aviso": "!", "falta": "✗", "info": "·"}


def como_texto(res) -> str:
    out = []
    for x in res:
        out.append(f" {SIMBOLO[x['estado']]} {x['area']}: {x['detalle']}")
        if x["como"]:
            out.append(f"     → {x['como']}")
    return "\n".join(out)
