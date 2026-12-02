#!/usr/bin/env bash
# Iniciar cachai en Linux: ./iniciar-linux.sh
cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
  if [ -x "$HOME/.local/bin/uv" ]; then
    export PATH="$HOME/.local/bin:$PATH"
  else
    echo "Instalando uv por primera vez (solo una vez)..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
fi

echo "Preparando cachai... la primera vez puede tardar unos minutos."
exec uv run iniciar.py
