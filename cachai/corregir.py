"""Corrector chileno (OPCIONAL): revisa transcripciones y propone arreglos.

Whisper a veces "oye" un chilenismo como una palabra parecida del español
estándar (o del inglés): "cachai" → "cachay"/"cash ahí", "caleta" → "galleta",
"cuático" → "cuántico", "po" → "pues"... Un modelo de lenguaje que conoce el
castellano de Chile puede detectar esos casos.

Cómo funciona, y por qué es seguro:
- El modelo NO reescribe el texto. Solo propone **cambios puntuales**
  (texto original → texto corregido, con su motivo) y anota sus **dudas**.
- El programa aplica únicamente los cambios cuyo texto original aparece tal
  cual en la transcripción Y que se parecen a lo oído (un error de audición
  cambia pocas letras; "caleta → cachai" se descarta). Todo lo demás queda igual.
- Se conservan SIEMPRE la transcripción original y la lista de cambios, para
  que una persona revise. El corrector propone; la persona decide.
- Instrucción explícita: no "corregir" la gramática ni estandarizar el
  dialecto (si alguien dijo "pa'", "po" o "weón", se queda así).

Si una transcripción ya está bien, lo correcto es que el corrector no cambie
nada. Úsalo solo cuando sospeches errores (por ejemplo, confianza baja).
"""
from __future__ import annotations

import difflib
import time
from typing import Callable

import pandas as pd

from .llm import Cliente, ErrorLLM

INSTRUCCION_SISTEMA = (
    "Eres un/a lingüista chileno/a que revisa transcripciones automáticas (hechas con Whisper) "
    "de habla en español de Chile, para una investigación. Conoces muy bien los modismos chilenos "
    "y sabes cómo los suele confundir un transcriptor automático. Eres conservador/a: solo "
    "propones un cambio cuando es muy probable que la palabra se haya oído mal. Respondes en JSON."
)

CONFUSIONES_TIPICAS = """\
Confusiones típicas de Whisper con el castellano de Chile (oído → probablemente dicho):
- "cachay", "cash ahí", "catchy", "cachái" → "cachai";  "cachaste", "cachar" están bien
- "pues" al final de frase, "pó", "por" suelto → "po"  (ej. "ya pues" → "ya po", "sí por" → "sipo")
- "huevón", "we on", "güeón" → "weón" (respeta la forma que corresponda; no la censures)
- "galleta" (cuando significa mucho) → "caleta";  "cuántico" → "cuático"
- "va a can", "bacan" → "bacán";  "fone" → "fome";  "polo lo", "pololó" → "pololo"
- "la mico", "la mitro" → "la micro";  "lucas" (dinero) está bien; "al tiro" (inmediatamente)
- "arto", "a arto" → "harto";  "garsón" → "garzón"
- "la pega" (trabajo), "carrete" (fiesta), "harto" (mucho), "piola", "pucha", "nica", "al lote"
Ojo: "caleta" (mucho), "fome", "bacán", "pololo", "luca" ya son chilenismos correctos: no los cambies.
"""

# Fragmentos oídos que pueden sonar distinto de lo dicho (se aceptan aunque no se parezcan
# en la escritura). Cualquier otro cambio debe parecerse a lo oído: un error de audición
# cambia pocas letras; si el cambio es muy distinto, probablemente es el modelo inventando.
CONFUSIONES_CONOCIDAS = {"pues", "pó", "por", "huevón", "we on", "güeón", "va a can", "cash ahí",
                         "catchy", "galleta", "cuántico", "fone", "la mico", "la mitro"}
PARECIDO_MINIMO = 0.6

ESQUEMA = {
    "type": "object",
    "properties": {
        "cambios": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "original": {"type": "string"},
                    "corregido": {"type": "string"},
                    "motivo": {"type": "string"},
                },
                "required": ["original", "corregido", "motivo"],
            },
        },
        "dudas": {"type": "array", "items": {"type": "string"}},
        "evaluacion": {"type": "string", "enum": ["bien", "corregida", "dudosa"]},
    },
    "required": ["cambios", "dudas", "evaluacion"],
}


def construir_mensajes(texto: str, contexto: str = "") -> list[dict]:
    partes = [CONFUSIONES_TIPICAS]
    if contexto:
        partes.append(f"Contexto de la grabación (lo da el equipo de investigación): {contexto}")
    partes.append(
        "Reglas:\n"
        "1. Corrige SOLO palabras o frases cortas que probablemente se oyeron mal.\n"
        "2. NO corrijas la gramática, NO cambies el estilo, NO estandarices el dialecto, "
        "NO agregues ni quites ideas, NO cambies la puntuación salvo que sea parte del error.\n"
        "3. En 'original' copia el fragmento EXACTO tal como aparece en la transcripción "
        "(mismas mayúsculas y tildes), lo más corto posible.\n"
        "4. NO cambies género, número, personas ni nombres propios (si dice 'mi polola', es "
        "'mi polola'). NO inventes palabras: el resultado debe ser una palabra real o un "
        "chilenismo conocido.\n"
        "5. Si no estás seguro/a, no lo cambies: anótalo en 'dudas'.\n"
        "6. evaluacion: 'bien' si no hay nada que corregir, 'corregida' si propones cambios, "
        "'dudosa' si hay partes que no se entienden y conviene escuchar el audio.")
    partes.append(f'Transcripción automática:\n"""{texto}"""')
    return [{"role": "system", "content": INSTRUCCION_SISTEMA},
            {"role": "user", "content": "\n\n".join(partes)}]


def aplicar_cambios(texto: str, cambios: list[dict]) -> tuple[str, list[dict], list[dict]]:
    """Aplica solo los cambios cuyo 'original' está tal cual en el texto.

    Devuelve (texto corregido, cambios aplicados, cambios descartados).
    """
    aplicados, descartados = [], []
    for c in cambios:
        orig, nuevo = str(c.get("original", "")), str(c.get("corregido", ""))
        if not orig or orig == nuevo:
            continue
        parecido = difflib.SequenceMatcher(None, orig.lower(), nuevo.lower()).ratio()
        conocida = any(k in orig.lower() for k in CONFUSIONES_CONOCIDAS)
        if parecido < PARECIDO_MINIMO and not conocida:
            descartados.append({**c, "por_que": f"muy distinto de lo oído (parecido {parecido:.2f})"})
            continue
        if orig in texto:
            texto = texto.replace(orig, nuevo, 1)
            aplicados.append(c)
        else:
            descartados.append({**c, "por_que": "el fragmento no aparece tal cual"})
    return texto, aplicados, descartados


def corregir_texto(texto: str, cliente: Cliente, contexto: str = "") -> dict:
    """Revisa UNA transcripción. Devuelve texto corregido, cambios, dudas y evaluación."""
    if texto is None or pd.isna(texto) or not str(texto).strip():
        return {"texto_corregido": "", "cambios": [], "descartados": [], "dudas": [],
                "evaluacion": "vacía"}
    r = cliente.chat_json(construir_mensajes(str(texto), contexto), ESQUEMA, max_tokens=1500)
    corregido, aplicados, descartados = aplicar_cambios(str(texto), r.get("cambios", []) or [])
    evaluacion = r.get("evaluacion", "")
    if evaluacion == "corregida" and not aplicados:
        evaluacion = "bien"
    return {"texto_corregido": corregido, "cambios": aplicados, "descartados": descartados,
            "dudas": [str(d) for d in r.get("dudas", []) or []], "evaluacion": evaluacion}


def _resumen_cambios(cambios: list[dict]) -> str:
    return "; ".join(f"{c['original']} → {c['corregido']}" for c in cambios)


def corregir_tabla(df: pd.DataFrame, columna: str, cliente: Cliente, contexto: str = "",
                   progreso: Callable[[int, int, str], None] | None = None,
                   registrar: bool = True, proyecto: str | None = None,
                   nombre_datos: str = "") -> pd.DataFrame:
    """Revisa una columna de transcripciones. Agrega columnas (la original no se toca):

        texto_corregido   la transcripción con los cambios aplicados
        cambios           "oído → corregido; ..." (aplicados)
        descartados       cambios propuestos que NO se aplicaron (muy distintos, o no encontrados)
        dudas             partes que conviene escuchar de nuevo
        evaluacion        bien / corregida / dudosa
    """
    from . import bitacora
    from .registro import info_entorno, info_modelo, parametros

    df = df.reset_index(drop=True)
    sol = bitacora.Solicitud("correccion", proyecto) if registrar else None
    if sol is not None:
        sol.guardar_meta({"tipo": "correccion", "modelo": info_modelo(cliente),
                          "parametros": parametros(cliente), "entorno": info_entorno(cliente),
                          "datos": {"archivo": nombre_datos, "columna": columna, "filas": len(df)},
                          "contexto": contexto,
                          "prompt": {"sistema": INSTRUCCION_SISTEMA,
                                     "usuario_plantilla": construir_mensajes("{TRANSCRIPCION}", contexto)[1]["content"],
                                     "esquema_json": ESQUEMA}})
    cliente.liberar_memoria()
    filas, t0 = [], time.time()
    try:
        for i, texto in enumerate(df[columna].tolist()):
            try:
                r = corregir_texto(texto, cliente, contexto)
                fila = {"texto_corregido": r["texto_corregido"], "cambios": _resumen_cambios(r["cambios"]),
                        "descartados": _resumen_cambios(r["descartados"]),
                        "dudas": " | ".join(r["dudas"]), "evaluacion": r["evaluacion"],
                        "error_corrector": ""}
            except ErrorLLM as e:
                fila = {"texto_corregido": texto, "cambios": "", "descartados": "", "dudas": "",
                        "evaluacion": "error", "error_corrector": str(e)}
            filas.append(fila)
            if sol is not None:
                parcial = df.iloc[[i]].copy()
                for k, v in fila.items():
                    parcial[k] = [v]
                sol.agregar_filas(parcial)
                sol.actualizar_meta(avance={"hechas": i + 1, "total": len(df)})
            if progreso:
                progreso(i + 1, len(df), str(texto)[:60])
    except BaseException as e:
        if sol is not None:
            sol.terminar("interrumpida", error=f"{type(e).__name__}: {e}"[:300])
        raise
    salida = pd.concat([df, pd.DataFrame(filas)], axis=1)
    if not (salida["error_corrector"] != "").any():
        salida = salida.drop(columns="error_corrector")
    if sol is not None:
        sol.terminar(duracion_seg=round(time.time() - t0, 1),
                     resumen=salida["evaluacion"].value_counts().to_dict())
        salida.attrs["archivo_meta"] = str(sol.ruta_meta)
        salida.attrs["registro"] = sol.meta
    return salida
