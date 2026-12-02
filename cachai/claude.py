"""Proveedores de Claude (Anthropic) — OPCIONALES y EN LA NUBE.

⚠️  Con estos proveedores el texto de las respuestas SÍ sale de tu computador
y se envía a Anthropic. Úsalos solo si tu consentimiento informado y tu comité
de ética lo permiten (o con datos no sensibles / anonimizados).

Dos formas de usar Claude:

1. "claude-code": usa el programa Claude Code ya instalado y con sesión
   iniciada en tu computador (`claude -p`). No necesitas clave de API: se usa
   tu suscripción. Requiere tener `claude` en el PATH.

2. "anthropic": usa la API de Anthropic con una clave (variable de entorno
   ANTHROPIC_API_KEY, o se escribe en la barra lateral). Se paga por uso;
   Claude Haiku es muy barato (≈ USD 0,0003 por respuesta en nuestras pruebas).

Diferencias con Ollama para la reproducibilidad: los modelos de Claude no
aceptan semilla ni temperatura, y Anthropic puede actualizar su
infraestructura. El registro anota el modelo exacto (p. ej. claude-haiku-5-5)
y la fecha; la réplica mide cuánto coincide, como siempre.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess

MODELOS_CLAUDE = {
    "claude-haiku-5-5": "Rápido y muy barato. Suficiente para clasificar temas.",
    "claude-sonnet-5-5": "Más capaz, ~20× el costo de Haiku.",
    "claude-opus-5-5": "El más capaz de la familia Opus, ~40× el costo de Haiku.",
}
# Claude Code acepta alias cortos
ALIAS_CLAUDE_CODE = {"claude-haiku-5-5": "haiku", "claude-sonnet-5-5": "sonnet",
                     "claude-opus-5-5": "opus"}


def claude_code_disponible() -> bool:
    return shutil.which("claude") is not None


def clave_anthropic(clave: str = "") -> str:
    return clave or os.environ.get("ANTHROPIC_API_KEY", "")


def _separar(mensajes: list[dict]) -> tuple[str, str]:
    """[system, user] -> (texto de sistema, texto de usuario)."""
    sistema = "\n\n".join(m["content"] for m in mensajes if m["role"] == "system")
    usuario = "\n\n".join(m["content"] for m in mensajes if m["role"] == "user")
    return sistema, usuario


def _sin_extras(esquema: dict) -> dict:
    """Las salidas estructuradas de Claude exigen additionalProperties: false en cada objeto."""
    if isinstance(esquema, dict):
        e = {k: _sin_extras(v) for k, v in esquema.items()}
        if e.get("type") == "object":
            e.setdefault("additionalProperties", False)
            e.setdefault("required", list(e.get("properties", {})))
        return e
    if isinstance(esquema, list):
        return [_sin_extras(x) for x in esquema]
    return esquema


# --------------------------------------------------------------- API (SDK)
def chat_json_anthropic(modelo: str, mensajes: list[dict], esquema: dict, max_tokens: int,
                        clave: str = "", tiempo_max: int = 600) -> tuple[dict, dict]:
    """Llama a la API de Anthropic con salida estructurada. Devuelve (json, info_uso)."""
    from .llm import ErrorLLM, RespuestaTruncada

    try:
        import anthropic
    except ImportError as e:
        raise ErrorLLM("Falta el paquete 'anthropic'. Ejecuta `uv sync` en la carpeta del "
                       "proyecto.") from e
    if not clave_anthropic(clave):
        raise ErrorLLM("Falta la clave de la API de Anthropic. Créala en "
                       "https://platform.claude.com/ y escríbela en la barra lateral "
                       "(o define la variable de entorno ANTHROPIC_API_KEY).")
    sistema, usuario = _separar(mensajes)
    client = anthropic.Anthropic(api_key=clave_anthropic(clave), timeout=float(tiempo_max))
    try:
        r = client.messages.create(
            model=modelo,
            # el razonamiento interno también usa tokens: se da holgura
            max_tokens=max(max_tokens, 4096),
            system=sistema,
            messages=[{"role": "user", "content": usuario}],
            output_config={"effort": "low",
                           "format": {"type": "json_schema", "schema": _sin_extras(esquema)}},
        )
    except anthropic.AuthenticationError as e:
        raise ErrorLLM("La clave de la API de Anthropic no es válida.") from e
    except anthropic.NotFoundError as e:
        raise ErrorLLM(f"El modelo '{modelo}' no existe en la API de Anthropic.") from e
    except anthropic.RateLimitError as e:
        raise ErrorLLM("Límite de uso de la API alcanzado; espera un momento.") from e
    except anthropic.APIStatusError as e:
        raise ErrorLLM(f"La API de Anthropic respondió {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise ErrorLLM("No pude conectarme a la API de Anthropic (¿hay internet?).") from e

    if r.stop_reason == "refusal":
        raise ErrorLLM("Claude declinó responder esta solicitud.")
    if r.stop_reason == "max_tokens":
        raise RespuestaTruncada("Claude alcanzó el máximo de tokens sin terminar.")
    texto = next((b.text for b in r.content if b.type == "text"), "")
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as e:
        raise ErrorLLM(f"Claude no devolvió un JSON válido: {texto[:200]!r}") from e
    uso = {"tokens_entrada": r.usage.input_tokens, "tokens_salida": r.usage.output_tokens,
           "id_solicitud": getattr(r, "_request_id", None)}
    return datos, uso


# ------------------------------------------------------------- Claude Code
def chat_json_claude_code(modelo: str, mensajes: list[dict], esquema: dict,
                          tiempo_max: int = 600) -> tuple[dict, dict]:
    """Usa `claude -p` (Claude Code, con tu sesión iniciada). Devuelve (json, info_uso)."""
    from .llm import ErrorLLM

    if not claude_code_disponible():
        raise ErrorLLM("No encontré el programa `claude` (Claude Code). Instálalo desde "
                       "https://claude.com/claude-code e inicia sesión una vez.")
    sistema, usuario = _separar(mensajes)
    cmd = ["claude", "-p", "--model", ALIAS_CLAUDE_CODE.get(modelo, modelo),
           "--output-format", "json", "--no-session-persistence",
           "--setting-sources", "", "--tools", "",          # sin herramientas ni configuración local
           "--system-prompt", sistema,
           "--json-schema", json.dumps(_sin_extras(esquema), ensure_ascii=False)]
    try:
        # el texto va por la entrada estándar (no hay límite de largo de la línea de comandos)
        proc = subprocess.run(cmd, input=usuario, capture_output=True, text=True,
                              timeout=tiempo_max, encoding="utf-8")
    except subprocess.TimeoutExpired as e:
        raise ErrorLLM("Claude Code tardó demasiado en responder.") from e
    try:
        salida = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        detalle = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["sin detalle"]
        raise ErrorLLM(f"Claude Code falló: {detalle[0][:300]}") from e
    if salida.get("is_error") or salida.get("subtype") != "success":
        raise ErrorLLM(f"Claude Code respondió con error: {str(salida.get('result'))[:300]}")
    datos = salida.get("structured_output")
    if datos is None:
        try:
            datos = json.loads(salida.get("result", ""))
        except json.JSONDecodeError as e:
            raise ErrorLLM("Claude Code no devolvió un JSON válido.") from e
    uso = {"costo_usd": salida.get("total_cost_usd"),
           "modelo_real": next(iter(salida.get("modelUsage", {}) or {}), None)}
    return datos, uso
