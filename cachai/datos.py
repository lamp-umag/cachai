"""Leer y guardar tablas sin dolores de cabeza.

Excel en español guarda los CSV con punto y coma (;) y a veces con
codificación Windows-1252. Aquí se detecta todo eso automáticamente.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

import pandas as pd


def leer_tabla(origen, nombre: str | None = None) -> pd.DataFrame:
    """Lee un CSV, TSV o Excel desde una ruta o un archivo subido.

    `origen` puede ser una ruta (str/Path), bytes o un objeto tipo archivo.
    """
    if isinstance(origen, (str, Path)):
        nombre = nombre or str(origen)
        datos = Path(origen).read_bytes()
    elif isinstance(origen, bytes):
        datos = origen
    else:  # archivo subido (Streamlit) u objeto similar
        nombre = nombre or getattr(origen, "name", "")
        datos = origen.read()
    nombre = (nombre or "").lower()

    if nombre.endswith((".xlsx", ".xls")):
        return pd.read_excel(io.BytesIO(datos))

    texto = None
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = datos.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    try:
        sep = csv.Sniffer().sniff(texto[:5000], delimiters=",;\t|").delimiter
    except csv.Error:
        sep = ","
    return pd.read_csv(io.StringIO(texto), sep=sep)


def a_csv(df: pd.DataFrame, para_excel: bool = False) -> bytes:
    """CSV listo para descargar.

    para_excel=True usa ';' y BOM, que es lo que espera Excel en español
    (así las tildes y las columnas se ven bien al hacer doble clic).
    """
    if para_excel:
        return df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
    return df.to_csv(index=False).encode("utf-8")


def a_excel(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    return buf.getvalue()


def guardar_tabla(df: pd.DataFrame, ruta) -> Path:
    ruta = Path(ruta)
    if ruta.suffix.lower() == ".xlsx":
        df.to_excel(ruta, index=False)
    else:
        ruta.write_bytes(a_csv(df))
    return ruta
