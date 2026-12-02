"""Qué modelo de lenguaje se usó (para el registro del corrector). Igual que en codificai."""
from __future__ import annotations

import platform
import sys
from importlib import metadata

import requests


def _version(paquete: str) -> str | None:
    try:
        return metadata.version(paquete)
    except metadata.PackageNotFoundError:
        return None


def info_entorno(cliente=None) -> dict:
    ent = {
        "cachai": _version("cachai"),
        "python": sys.version.split()[0],
        "sistema": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "pandas": _version("pandas"),
    }
    if cliente is not None and cliente.tipo == "ollama":
        try:
            ent["ollama"] = requests.get(cliente.url + "/api/version", timeout=3).json().get("version")
        except (requests.RequestException, ValueError):
            ent["ollama"] = None
    return ent


def info_modelo(cliente) -> dict:
    """Identifica el modelo con precisión: el nombre puede cambiar de versión, el digest no.

    También deja constancia de DÓNDE se procesaron los datos (local o nube).
    """
    info = {"servidor": cliente.tipo, "nombre": cliente.modelo,
            "ubicacion": "local" if cliente.es_local else "nube"}
    if cliente.tipo in ("anthropic", "claude-code"):
        info["datos_enviados_a"] = "Anthropic (nube)"
    elif not cliente.es_local:
        info["datos_enviados_a"] = cliente.url
    if cliente.tipo != "ollama":
        return info
    try:
        tags = requests.get(cliente.url + "/api/tags", timeout=5).json().get("models", [])
        nombre = cliente.modelo if ":" in cliente.modelo else cliente.modelo + ":latest"
        m = next((t for t in tags if t["name"] == nombre), None)
        if m:
            d = m.get("details", {})
            info.update({"digest": m.get("digest"), "bytes": m.get("size"),
                         "familia": d.get("family"), "parametros": d.get("parameter_size"),
                         "cuantizacion": d.get("quantization_level")})
        show = requests.post(cliente.url + "/api/show", json={"model": cliente.modelo},
                             timeout=10).json()
        mi = show.get("model_info", {})
        info.update({
            "modelo_base": mi.get("general.base_model.0.name") or mi.get("general.basename"),
            "repositorio": mi.get("general.base_model.0.repo_url"),
            "licencia": mi.get("general.license.name") or mi.get("general.license"),
        })
    except (requests.RequestException, ValueError, KeyError):
        pass
    return {k: v for k, v in info.items() if v is not None}


def parametros(cliente) -> dict:
    if cliente.tipo in ("anthropic", "claude-code"):
        # los modelos actuales de Claude no aceptan temperatura ni semilla
        return {"temperatura": "no aplica (Claude)", "semilla": "no aplica (Claude)",
                "esfuerzo": "low" if cliente.tipo == "anthropic" else "por defecto de Claude Code",
                "max_tokens_respuesta": cliente.max_tokens}
    return {"temperatura": cliente.temperatura, "semilla": cliente.semilla,
            "contexto_tokens": cliente.contexto, "max_tokens_respuesta": cliente.max_tokens,
            "razonamiento": False, "modelo_recien_cargado": cliente.tipo == "ollama"}
