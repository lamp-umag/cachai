#!/bin/bash
# Doble clic para iniciar cachai en Mac.
# Si macOS dice que "no se puede abrir", haz clic derecho > Abrir.
cd "$(dirname "$0")"

# ¿hay un uv que funcione? (a veces existe el comando pero no está bien configurado)
if ! uv --version >/dev/null 2>&1; then
  if [ -x "$HOME/.local/bin/uv" ] && "$HOME/.local/bin/uv" --version >/dev/null 2>&1; then
    export PATH="$HOME/.local/bin:$PATH"
  else
    echo "Instalando uv por primera vez (solo una vez)..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
fi

echo "Preparando cachai... la primera vez puede tardar unos minutos."
uv run iniciar.py || { echo; echo "Algo falló. Toma una captura de esta ventana."; read -r -p "Presiona Enter para cerrar"; }
