"""Conexión con el modelo de lenguaje.

En cachai el modelo de lenguaje solo se usa para el CORRECTOR (opcional):
revisar transcripciones y proponer arreglos de palabras mal oídas.
(Este módulo es el mismo de codificai, la herramienta hermana.)

Todo habla con el modelo a través de `Cliente.chat_json`,
que envía una conversación y recibe un JSON con la forma pedida (un "esquema").
Así, cambiar de proveedor no cambia nada más del programa.

Proveedores (`Cliente.tipo`):

  "ollama"       LOCAL (recomendado). Ollama corre en tu computador y escucha en
                 http://localhost:11434. Nada sale de tu computador.
  "openai"       Cualquier servidor con el formato de OpenAI. Puede ser LOCAL
                 (LM Studio, llama.cpp: http://localhost:1234/v1) o EN LA NUBE
                 (OpenAI, Groq, OpenRouter...; necesita clave de API).
  "claude-code"  EN LA NUBE. Claude (Anthropic) a través de Claude Code ya
                 instalado y con sesión iniciada. Ver claude.py.
  "anthropic"    EN LA NUBE. API de Anthropic con clave. Ver claude.py.

⚠️ Con los proveedores en la nube el texto de las respuestas se envía a una
empresa externa. `Cliente.es_local` lo indica y queda en el registro.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Callable

import requests

# Modelo recomendado para empezar: pequeño (~2 GB), rápido en CPU y bueno
# siguiendo instrucciones en español. Ver docs/modelos.md para alternativas.
MODELO_POR_DEFECTO = "qwen3:4b"  # para el corrector: mejor criterio con modismos

MODELOS_SUGERIDOS = {
    "qwen2.5:3b": "Rápido (1,9 GB). Corrige lo evidente.",
    "qwen3:4b": "Mejor criterio para modismos (2,5 GB), algo más lento.",
    "qwen3.5:4b": "El más cuidadoso de los locales (3,3 GB), más lento.",
    "qwen2.5:1.5b": "Para computadores modestos (1 GB). Corrige poco.",
}


TIPOS = {
    "ollama": "Ollama (local, recomendado)",
    "openai": "Compatible con OpenAI (LM Studio local, u OpenAI/otros en la nube)",
    "claude-code": "Claude vía Claude Code (nube, usa tu sesión de Claude Code)",
    "anthropic": "Claude vía API de Anthropic (nube, con clave)",
}


class ErrorLLM(RuntimeError):
    """Error al conversar con el modelo (servidor apagado, modelo faltante, etc.)."""


class RespuestaTruncada(ErrorLLM):
    """El modelo alcanzó el máximo de tokens sin terminar (suele ser un modelo dando vueltas)."""


def _url_ollama() -> str:
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").strip()
    if not host.startswith("http"):
        host = "http://" + host
    host = host.replace("0.0.0.0", "localhost")
    if host.count(":") == 1:  # sin puerto
        host += ":11434"
    return host.rstrip("/")


@dataclass
class Cliente:
    """Todo lo necesario para hablar con un modelo, y nada más.

    Los parámetros que afectan el resultado (modelo, temperatura, semilla,
    contexto, max_tokens) quedan en el registro de cada solicitud.
    La clave de API (si la hay) NUNCA se guarda en el registro.
    """

    modelo: str = MODELO_POR_DEFECTO
    tipo: str = "ollama"
    url: str = field(default_factory=_url_ollama)
    temperatura: float = 0.0
    semilla: int = 42
    contexto: int = 8192
    max_tokens: int = 512  # tope de la respuesta: evita que un modelo pequeño "dé vueltas"
    tiempo_max: int = 600  # segundos por respuesta
    clave_api: str = field(default="", repr=False)  # solo para proveedores en la nube
    uso: list = field(default_factory=list, repr=False)  # costos/tokens informados (nube)

    @property
    def es_local(self) -> bool:
        """¿Los datos se quedan en este computador?"""
        if self.tipo == "ollama":
            return True
        if self.tipo == "openai":
            return any(h in self.url for h in ("localhost", "127.0.0.1", "0.0.0.0"))
        return False

    # ------------------------------------------------------------------ estado
    def activo(self) -> bool:
        """¿Está disponible el modelo? (servidor encendido / programa o clave presentes)"""
        if self.tipo == "claude-code":
            from .claude import claude_code_disponible
            return claude_code_disponible()
        if self.tipo == "anthropic":
            from .claude import clave_anthropic
            return bool(clave_anthropic(self.clave_api))
        try:
            ruta = "/api/tags" if self.tipo == "ollama" else "/models"
            r = requests.get(self.url + ruta, timeout=3, headers=self._cabeceras())
            return r.ok
        except requests.RequestException:
            return False

    def _cabeceras(self) -> dict:
        return {"Authorization": f"Bearer {self.clave_api}"} if self.clave_api else {}

    def modelos_instalados(self) -> list[str]:
        if self.tipo in ("claude-code", "anthropic"):
            from .claude import MODELOS_CLAUDE
            return list(MODELOS_CLAUDE)
        try:
            if self.tipo == "ollama":
                r = requests.get(self.url + "/api/tags", timeout=5)
                r.raise_for_status()
                return sorted(m["name"] for m in r.json().get("models", []))
            r = requests.get(self.url + "/models", timeout=5, headers=self._cabeceras())
            r.raise_for_status()
            return sorted(m["id"] for m in r.json().get("data", []))
        except requests.RequestException as e:
            raise ErrorLLM(f"No pude conectarme a {self.url}: {e}") from e

    def modelo_disponible(self) -> bool:
        try:
            instalados = self.modelos_instalados()
        except ErrorLLM:
            return False
        if self.tipo != "ollama":
            return True  # LM Studio, la nube, etc.: el modelo ya está disponible
        nombre = self.modelo if ":" in self.modelo else self.modelo + ":latest"
        return nombre in instalados

    def descargar_modelo(self, progreso: Callable[[str, float | None], None] | None = None) -> None:
        """Descarga el modelo con Ollama (solo la primera vez; puede tardar)."""
        if self.tipo != "ollama":
            raise ErrorLLM("La descarga automática solo funciona con Ollama.")
        try:
            with requests.post(self.url + "/api/pull", json={"model": self.modelo},
                               stream=True, timeout=None) as r:
                r.raise_for_status()
                for linea in r.iter_lines():
                    if not linea:
                        continue
                    d = json.loads(linea)
                    if "error" in d:
                        raise ErrorLLM(d["error"])
                    frac = None
                    if d.get("total"):
                        frac = d.get("completed", 0) / d["total"]
                    if progreso:
                        progreso(d.get("status", ""), frac)
        except requests.RequestException as e:
            raise ErrorLLM(f"No pude descargar {self.modelo}: {e}") from e

    def liberar_memoria(self) -> None:
        """Saca el modelo de la RAM (útil al comparar varios modelos en un computador modesto)."""
        if self.tipo == "ollama":
            try:
                requests.post(self.url + "/api/generate",
                              json={"model": self.modelo, "keep_alive": 0}, timeout=30)
            except requests.RequestException:
                pass

    # ------------------------------------------------------------------- chat
    def chat_json(self, mensajes: list[dict], esquema: dict, max_tokens: int | None = None) -> dict:
        """Envía la conversación y obliga al modelo a responder un JSON con `esquema`."""
        tope = max_tokens or self.max_tokens
        if self.tipo in ("claude-code", "anthropic"):
            from . import claude
            if self.tipo == "claude-code":
                datos, uso = claude.chat_json_claude_code(self.modelo, mensajes, esquema,
                                                          self.tiempo_max)
            else:
                datos, uso = claude.chat_json_anthropic(self.modelo, mensajes, esquema, tope,
                                                        self.clave_api, self.tiempo_max)
            self.uso.append(uso)
            return datos
        if self.tipo == "ollama":
            texto = self._chat_ollama(mensajes, esquema, tope)
        else:
            texto = self._chat_openai(mensajes, esquema, tope)
        try:
            return json.loads(texto)
        except json.JSONDecodeError as e:
            raise ErrorLLM(f"El modelo no devolvió un JSON válido: {texto[:200]!r}") from e

    def _chat_ollama(self, mensajes, esquema, tope) -> str:
        cuerpo = {
            "model": self.modelo,
            "messages": mensajes,
            "format": esquema,
            "stream": False,
            "think": False,  # los modelos "que razonan" responden directo
            "keep_alive": "10m",
            "options": {
                "temperature": self.temperatura,
                "seed": self.semilla,
                "num_ctx": self.contexto,
                "num_predict": tope,
            },
        }
        r = self._post("/api/chat", cuerpo)
        if r.status_code == 400 and "think" in r.text:
            cuerpo.pop("think")  # modelo sin modo de razonamiento
            r = self._post("/api/chat", cuerpo)
        if r.status_code == 404:
            raise ErrorLLM(f"El modelo '{self.modelo}' no está instalado. "
                           f"Descárgalo con: ollama pull {self.modelo}")
        if not r.ok:
            raise ErrorLLM(f"Ollama respondió {r.status_code}: {r.text[:300]}")
        d = r.json()
        if d.get("done_reason") == "length":
            raise RespuestaTruncada(f"El modelo superó {tope} tokens sin terminar su respuesta.")
        return d["message"]["content"]

    def _chat_openai(self, mensajes, esquema, tope) -> str:
        if not self.es_local:
            # en la nube muchos modelos "razonan" antes de responder y gastan tokens en eso
            tope = max(tope, 4096)
        cuerpo = {
            "model": self.modelo,
            "messages": mensajes,
            "temperature": self.temperatura,
            "seed": self.semilla,
            "max_tokens": tope,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "respuesta", "schema": esquema, "strict": True},
            },
        }
        r = self._post("/chat/completions", cuerpo)
        if not r.ok:
            raise ErrorLLM(f"El servidor respondió {r.status_code}: {r.text[:300]}")
        eleccion = r.json()["choices"][0]
        if eleccion.get("finish_reason") == "length":
            raise RespuestaTruncada(f"El modelo superó {tope} tokens sin terminar su respuesta.")
        return eleccion["message"]["content"]

    def _post(self, ruta, cuerpo):
        try:
            return requests.post(self.url + ruta, json=cuerpo, timeout=self.tiempo_max,
                                 headers=self._cabeceras())
        except requests.ConnectionError as e:
            raise ErrorLLM(
                f"No hay un modelo escuchando en {self.url}. "
                "¿Abriste Ollama? (en Windows/Mac: abre la aplicación Ollama; "
                "en Linux: `ollama serve`)") from e
        except requests.Timeout as e:
            raise ErrorLLM("El modelo tardó demasiado en responder.") from e
