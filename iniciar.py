"""Inicia cachai: revisa el computador y abre la interfaz en el navegador.

Normalmente lo llaman los lanzadores `Iniciar-Windows.bat`, `Iniciar-Mac.command`
e `iniciar-linux.sh`. A mano: `uv run iniciar.py`
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import requests

from cachai import diagnostico
from cachai.llm import Cliente

AQUI = Path(__file__).parent


def puerto_libre(inicio=8601) -> int:
    for p in range(inicio, inicio + 50):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return inicio


def main():
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    print("=" * 64)
    print("  cachai · transcribir audios con Whisper en tu computador")
    print("=" * 64)
    print(diagnostico.como_texto(diagnostico.revisar("small", Cliente())))
    print("· Whisper se descarga solo la primera vez que transcribes (small ≈ 460 MB).")
    print("· El corrector (opcional) usa Ollama; transcribir no lo necesita.")
    print("· Requisitos: docs/requisitos.md")

    puerto = int(os.environ.get("CACHAI_PORT", 0)) or puerto_libre()
    url = f"http://localhost:{puerto}"
    print(f"· Abriendo la aplicación en {url} …")
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(AQUI / "app.py"), "--server.headless=true",
         f"--server.port={puerto}", "--server.address=localhost", "--browser.gatherUsageStats=false"],
        cwd=AQUI)
    for _ in range(60):
        try:
            if requests.get(url, timeout=1).ok:
                break
        except requests.RequestException:
            time.sleep(0.5)
    if not os.environ.get("CACHAI_SIN_NAVEGADOR"):
        webbrowser.open(url)
    print(f"\n  ✓ Listo. Si el navegador no se abrió, copia esta dirección: {url}")
    print("  Para cerrar cachai, cierra esta ventana (o presiona Ctrl+C).\n")
    try:
        proc.wait()
    except KeyboardInterrupt:
        proc.terminate()


if __name__ == "__main__":
    main()
