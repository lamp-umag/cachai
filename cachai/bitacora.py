"""Bitácora: TODO lo que se pide queda registrado en la carpeta `reg/`.

Organización
------------
    reg/
    └── <proyecto>/                                   (por defecto: "general")
        ├── 2026-12-03-10-15-02_transcripcion_meta.json      ← qué se pidió y cómo
        ├── 2026-12-03-10-15-02_transcripcion_resultado.csv  ← lo que se obtuvo (una fila por audio)
        ├── 2026-12-03-10-21-40_correccion_meta.json
        ├── 2026-12-03-10-21-40_correccion_resultado.csv
        └── ...

Reglas
------
- Cada solicitud = 2 archivos con el mismo sello de fecha y hora de INICIO
  (año-mes-día-hora-minuto-segundo), así se ordenan solos.
- `_meta.json`: tipo de solicitud, estado (en curso / completa / error),
  modelo y su versión exacta, parámetros, prompt (si hay corrección), audios
  usados (nombre y huella SHA-256), versiones de software, etc.
- `_resultado.csv`: el producto (transcripciones, comparación, corrección).
  Las transcripciones se van escribiendo audio por audio: si algo se corta,
  lo avanzado no se pierde.
- Pedir lo mismo dos veces no es problema: queda con otra hora.
- La carpeta es independiente de las descargas (.zip) de la interfaz.

La carpeta base es `reg/` dentro de la carpeta desde donde se ejecuta
cachai; se puede cambiar con la variable de entorno `CACHAI_REG`.
(Misma convención que codificai, la herramienta hermana.)
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

PROYECTO_POR_DEFECTO = "general"
EXTENSION_RESULTADO = {"transcripcion": "csv", "comparacion": "csv", "correccion": "csv"}


def carpeta_base() -> Path:
    return Path(os.environ.get("CACHAI_REG", "reg"))


def nombre_proyecto(nombre: str | None) -> str:
    """'Mi tesis 2026!' -> 'Mi_tesis_2026' (seguro como nombre de carpeta)."""
    limpio = re.sub(r"[^\w\-]+", "_", (nombre or "").strip(), flags=re.UNICODE).strip("_")
    return limpio or PROYECTO_POR_DEFECTO


def carpeta_proyecto(proyecto: str | None = None) -> Path:
    return carpeta_base() / nombre_proyecto(proyecto)


def proyectos() -> list[str]:
    """Proyectos existentes (subcarpetas de reg/)."""
    base = carpeta_base()
    if not base.exists():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir())


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


class Solicitud:
    """Una solicitud registrada: crea y mantiene sus dos archivos.

    Uso típico:
        s = Solicitud("codificacion", proyecto="tesis")
        s.guardar_meta({...})                 # al empezar (estado "en curso")
        s.agregar_filas(df_parcial)           # durante (opcional)
        s.guardar_resultado(df_final)         # o al final
        s.terminar(resumen={...})             # estado "completa"
    """

    def __init__(self, tipo: str, proyecto: str | None = None, inicio: datetime | None = None):
        self.tipo = tipo
        self.proyecto = nombre_proyecto(proyecto)
        self.inicio = inicio or datetime.now().astimezone()
        self.carpeta = carpeta_proyecto(self.proyecto)
        self.carpeta.mkdir(parents=True, exist_ok=True)
        sello = self.inicio.strftime("%Y-%m-%d-%H-%M-%S")
        base, k = f"{sello}_{tipo}", 2
        while (self.carpeta / f"{base}_meta.json").exists():  # dos pedidos en el mismo segundo
            base, k = f"{sello}-{k}_{tipo}", k + 1
        self.prefijo = base
        ext = EXTENSION_RESULTADO.get(tipo, "json")
        self.ruta_meta = self.carpeta / f"{base}_meta.json"
        self.ruta_resultado = self.carpeta / f"{base}_resultado.{ext}"
        self.meta: dict = {}

    # ---------------------------------------------------------------- meta
    def guardar_meta(self, meta: dict, estado: str = "en curso") -> None:
        self.meta = {"solicitud": {"tipo": self.tipo, "proyecto": self.proyecto,
                                   "inicio": self.inicio.isoformat(timespec="seconds"),
                                   "estado": estado,
                                   "archivo_resultado": self.ruta_resultado.name},
                     **{k: v for k, v in meta.items() if k != "solicitud"}}
        self.ruta_meta.write_text(_json(self.meta), encoding="utf-8")

    def actualizar_meta(self, **cambios) -> None:
        self.meta.update(cambios)
        self.ruta_meta.write_text(_json(self.meta), encoding="utf-8")

    def terminar(self, estado: str = "completa", error: str | None = None, **extra) -> None:
        sol = self.meta.setdefault("solicitud", {})
        sol["estado"] = estado
        sol["fin"] = datetime.now().astimezone().isoformat(timespec="seconds")
        if error:
            sol["error"] = error
        self.meta.update(extra)
        self.ruta_meta.write_text(_json(self.meta), encoding="utf-8")

    # ----------------------------------------------------------- resultado
    def guardar_resultado(self, resultado) -> None:
        if isinstance(resultado, pd.DataFrame):
            resultado.to_csv(self.ruta_resultado, index=False)
        else:
            self.ruta_resultado.write_text(_json(resultado), encoding="utf-8")

    def agregar_filas(self, filas: pd.DataFrame) -> None:
        """Agrega filas al CSV de resultado (escribe el encabezado la primera vez)."""
        nuevo = not self.ruta_resultado.exists()
        filas.to_csv(self.ruta_resultado, mode="a", header=nuevo, index=False)

    # ------------------------------------------------------------- reabrir
    @classmethod
    def abrir(cls, ruta_meta) -> "Solicitud":
        """Reabre una solicitud existente (para retomarla o actualizarla)."""
        ruta_meta = Path(ruta_meta)
        meta = json.loads(ruta_meta.read_text(encoding="utf-8"))
        s = cls.__new__(cls)
        sol = meta.get("solicitud", {})
        s.tipo = sol.get("tipo", "")
        s.proyecto = sol.get("proyecto", PROYECTO_POR_DEFECTO)
        s.inicio = datetime.fromisoformat(sol["inicio"]) if sol.get("inicio") else None
        s.carpeta = ruta_meta.parent
        s.prefijo = ruta_meta.name.removesuffix("_meta.json")
        s.ruta_meta = ruta_meta
        s.ruta_resultado = ruta_meta.parent / sol.get("archivo_resultado", f"{s.prefijo}_resultado.csv")
        s.meta = meta
        return s


def guardar_entrada(df: pd.DataFrame, proyecto: str | None, huella: str) -> Path:
    """Guarda una copia de la tabla de datos (una sola vez por huella) y devuelve su ruta."""
    carpeta = carpeta_proyecto(proyecto) / "entradas"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{huella[:12]}.csv"
    if not ruta.exists():
        # mismos bytes con que se calcula la huella (así se puede verificar la copia)
        ruta.write_bytes(df.to_csv(index=False).encode("utf-8"))
    return ruta


def ruta_relativa(ruta: Path) -> str:
    """Ruta de un archivo de la bitácora relativa a reg/ (para guardarla en un meta)."""
    try:
        return str(Path(ruta).resolve().relative_to(carpeta_base().resolve()))
    except ValueError:
        return str(ruta)


def resolver(relativa: str) -> Path:
    return carpeta_base() / relativa


def historial(proyecto: str | None = None) -> pd.DataFrame:
    """Lista de solicitudes de un proyecto (la más reciente primero)."""
    carpeta = carpeta_proyecto(proyecto)
    filas = []
    for ruta in sorted(carpeta.glob("*_meta.json"), reverse=True):
        try:
            meta = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        sol = meta.get("solicitud", {})
        estado = sol.get("estado", "?")
        res = carpeta / sol.get("archivo_resultado", "")
        if estado == "en curso":
            # si nadie escribe hace más de 2 minutos, se considera interrumpida
            ultimo = max(ruta.stat().st_mtime, res.stat().st_mtime if res.exists() else 0)
            if datetime.now().timestamp() - ultimo > 120:
                estado = "interrumpida"
        avance = meta.get("avance", {})
        filas.append({
            "inicio": sol.get("inicio", "")[:19].replace("T", " "),
            "tipo": sol.get("tipo", ""),
            "estado": estado,
            "modelo": meta.get("modelo", {}).get("nombre", ""),
            "datos": meta.get("datos", {}).get("archivo", ""),
            "avance": f"{avance.get('hechas', '')}/{avance.get('total', '')}" if avance else "",
            "meta": ruta.name,
        })
    return pd.DataFrame(filas, columns=["inicio", "tipo", "estado", "modelo", "datos", "avance", "meta"])
