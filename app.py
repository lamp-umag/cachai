"""Interfaz gráfica de cachai: transcribir audios con Whisper, en tu computador.

Para iniciarla: doble clic en el lanzador de tu sistema, o `uv run iniciar.py`.
"""
from __future__ import annotations

import io
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from cachai import bitacora, diagnostico
from cachai import transcripcion as tr
from cachai.claude import MODELOS_CLAUDE
from cachai.corregir import corregir_tabla
from cachai.datos import a_csv, a_excel, leer_tabla
from cachai.llm import MODELO_POR_DEFECTO as LLM_POR_DEFECTO, MODELOS_SUGERIDOS, TIPOS, Cliente

AQUI = Path(__file__).parent

st.set_page_config(page_title="cachai · transcribir audios con Whisper", page_icon="🎙️", layout="wide")
ss = st.session_state
ss.setdefault("tabla", None)        # última transcripción
ss.setdefault("corregida", None)    # última corrección


def ver_codigo(codigo: str, explicacion: str) -> None:
    """Desplegable con el código de Python equivalente a lo que hace el botón."""
    with st.expander("🐍 Así se hace en Python"):
        st.caption(explicacion)
        st.code("import cachai\n\n" + codigo.strip(), language="python")


def descargas(df: pd.DataFrame, base: str, clave: str) -> None:
    c1, c2, c3 = st.columns(3)
    c1.download_button("💾 CSV (para codificai, R, jamovi…)", a_csv(df), f"{base}.csv", "text/csv",
                       key=f"csv_{clave}", type="primary")
    c2.download_button("💾 CSV para Excel en español (;)", a_csv(df, para_excel=True),
                       f"{base}_excel.csv", "text/csv", key=f"xcsv_{clave}")
    c3.download_button("💾 Excel (.xlsx)", a_excel(df), f"{base}.xlsx", key=f"xlsx_{clave}")


# ============================================================== barra lateral
with st.sidebar:
    st.header("📁 Proyecto")
    existentes = bitacora.proyectos() or [bitacora.PROYECTO_POR_DEFECTO]
    ss.setdefault("proyecto", existentes[0])
    if ss.proyecto not in existentes:
        existentes.append(ss.proyecto)
    elegido = st.selectbox("Proyecto", existentes + ["➕ Nuevo proyecto…"],
                           index=existentes.index(ss.proyecto), label_visibility="collapsed")
    if elegido == "➕ Nuevo proyecto…":
        nuevo = st.text_input("Nombre del proyecto nuevo", placeholder="ej. entrevistas_2026")
        if st.button("Crear") and nuevo.strip():
            ss.proyecto = bitacora.nombre_proyecto(nuevo)
            bitacora.carpeta_proyecto(ss.proyecto).mkdir(parents=True, exist_ok=True)
            st.rerun()
    else:
        ss.proyecto = elegido
    st.caption(f"Todo queda registrado en `reg/{ss.proyecto}/` (ver 🗂️ Historial).")

    st.header("🎙️ Whisper")
    modelo_w = st.selectbox("Modelo de Whisper", list(tr.MODELOS_WHISPER),
                            index=list(tr.MODELOS_WHISPER).index(tr.MODELO_POR_DEFECTO),
                            format_func=lambda m: f"{m} — {tr.MODELOS_WHISPER[m]}")
    viable, msg = diagnostico.evaluar_whisper(modelo_w)
    if viable == "falta":
        st.error(msg)
    elif viable == "aviso":
        st.warning(msg)
    usar_prompt = st.checkbox("🇨🇱 Ayudar con vocabulario chileno", value=True,
                              help="Se le da a Whisper un texto previo con modismos; así los "
                                   "reconoce mejor. Edítalo según el tema de tus grabaciones.")
    prompt = st.text_area("Vocabulario / contexto", tr.PROMPT_CHILENO, height=100,
                          disabled=not usar_prompt) if usar_prompt else None

    st.header("✍️ Corrector (opcional)")
    tipo = st.selectbox("Proveedor", list(TIPOS), format_func=lambda t: TIPOS[t])
    clave = ""
    if tipo == "anthropic" or tipo == "openai":
        url = st.text_input("Dirección", "http://localhost:1234/v1") if tipo == "openai" else ""
        clave = st.text_input("Clave de API (no se registra)", type="password")
    else:
        url = ""
    cliente = Cliente(tipo=tipo, clave_api=clave or os.environ.get("OPENAI_API_KEY", "") if tipo == "openai" else clave)
    if url:
        cliente.url = url.rstrip("/")
    activo = cliente.activo()
    if tipo == "ollama":
        instalados = cliente.modelos_instalados() if activo else []
        opciones = list(dict.fromkeys(list(MODELOS_SUGERIDOS) + instalados))
        cliente.modelo = st.selectbox("Modelo del corrector", opciones,
                                      index=opciones.index(LLM_POR_DEFECTO) if LLM_POR_DEFECTO in opciones else 0)
        if not activo:
            st.info("Ollama no responde: el corrector no está disponible (transcribir sí).")
        elif not cliente.modelo_disponible():
            st.warning(f"Falta descargar {cliente.modelo}: en una terminal, `ollama pull {cliente.modelo}`.")
            activo = False
    elif tipo in ("claude-code", "anthropic"):
        cliente.modelo = st.selectbox("Modelo del corrector", list(MODELOS_CLAUDE))
    else:
        cliente.modelo = st.text_input("Modelo del corrector", "")
    if not cliente.es_local:
        st.error("⚠️ Con este proveedor **el texto de las transcripciones sale de tu computador**.")
        acepto = st.checkbox("Entiendo, y mis datos/consentimiento lo permiten")
    else:
        acepto = True
    corrector_listo = activo and acepto

# ==================================================================== cabecera
st.title("🎙️ cachai")
st.markdown("Transcribe **audios** (entrevistas, grupos focales, respuestas de voz) con Whisper "
            "**en tu propio computador**. Varios audios → una tabla con **una fila por audio**, "
            "lista para codificar con [codificai](https://github.com/lamp-umag/codificai). "
            "Opcional: un **corrector** que propone arreglos de modismos chilenos mal oídos.")

t_tr, t_co, t_cmp, t_hist, t_ayuda = st.tabs(
    ["🎙️ Transcribir", "✍️ Corregir", "🔬 Comparar modelos", "🗂️ Historial", "❓ Ayuda"])

# ================================================================= TRANSCRIBIR
with t_tr:
    st.subheader("🎙️ Transcribir")
    grabado = st.audio_input("Graba con tu micrófono")
    subidos = st.file_uploader("…o sube uno o muchos audios", accept_multiple_files=True,
                               type=[e.strip(".") for e in tr.EXTENSIONES_AUDIO])
    entradas = ([("grabacion.wav", grabado)] if grabado else []) + [(f.name, f) for f in (subidos or [])]
    por_segmento = st.radio("Una fila por…", ["audio", "segmento (frase)"], horizontal=True,
                            help="Para entrevistas largas, 'segmento' permite codificar cada "
                                 "fragmento por separado.").startswith("segmento")
    ver_codigo(f"""
tabla = cachai.transcribir_archivos(
    ["audio1.m4a", "audio2.m4a"],            # o: sorted(Path("carpeta").glob("*.m4a"))
    modelo="{modelo_w}", por_segmento={por_segmento},
    prompt={'cachai.PROMPT_CHILENO' if usar_prompt else None}, proyecto="{ss.proyecto}")
tabla.to_csv("transcripciones.csv", index=False)   # una fila por {'segmento' if por_segmento else 'audio'}
""", "Carga Whisper una vez, transcribe cada audio y arma la tabla. Cada audio se registra "
     "apenas termina, así que si se corta no se pierde lo hecho.")
    if st.button(f"📝 Transcribir {len(entradas)} audio(s)", type="primary", disabled=not entradas):
        with st.status(f"Transcribiendo con Whisper {modelo_w}…", expanded=True) as estado:
            barra = st.progress(0.0)

            def avance(i, n, nombre):
                barra.progress(i / n if n else 1.0)
                if nombre:
                    st.write(f"{i + 1}/{n}: {nombre}"
                             + ("  (la primera vez se descarga el modelo)" if i == 0 else ""))
            try:
                ss.tabla = tr.transcribir_archivos(entradas, modelo_w, por_segmento, prompt,
                                                   progreso=avance, proyecto=ss.proyecto)
                ss.corregida = None
                estado.update(label="Transcripción lista", state="complete")
            except Exception as e:  # noqa: BLE001
                estado.update(label="Error", state="error")
                st.error(f"No se pudo transcribir: {e}")
    if ss.tabla is not None:
        st.markdown("#### Transcripciones")
        st.caption("Puedes corregir el texto a mano directamente en la tabla. La columna "
                   "*confianza* es la seguridad de Whisper (más cerca de 0 = más seguro; "
                   "bajo −0,5 conviene revisar).")
        editada = st.data_editor(ss.tabla, use_container_width=True, key="ed_tabla",
                                 column_config={"texto": st.column_config.TextColumn(width="large")})
        if ss.tabla.attrs.get("archivo_meta"):
            st.caption("Registrado en `" + Path(ss.tabla.attrs["archivo_meta"]).name + "`.")
        descargas(editada, "transcripciones", "tr")

# ==================================================================== CORREGIR
with t_co:
    st.subheader("✍️ Corrector chileno (opcional)")
    st.markdown(
        "Un modelo de lenguaje revisa cada transcripción y **propone** arreglos de palabras "
        "probablemente mal oídas (\"cachay\" → \"cachai\", \"galleta\" → \"caleta\"…). No reescribe: "
        "solo se aplican cambios puntuales que se parecen a lo oído. La original **siempre se "
        "conserva** y tú decides.\n\n"
        "⚠️ En nuestras pruebas los modelos locales pequeños aciertan a veces y otras se equivocan; "
        "revisa siempre la columna *cambios*. Úsalo si sospechas errores (confianza baja).")
    fuente = st.radio("¿Qué corregir?", ["La última transcripción", "Subir una tabla (CSV/Excel)"],
                      horizontal=True)
    if fuente.startswith("La última"):
        df_c, nombre_c = ss.tabla, "transcripcion"
        if df_c is None:
            st.info("Primero transcribe algo en la pestaña 🎙️.")
    else:
        sub = st.file_uploader("Tabla con transcripciones", type=["csv", "xlsx"], key="sub_corr")
        df_c, nombre_c = (leer_tabla(sub, sub.name), sub.name) if sub else (None, "")
    if df_c is not None:
        cols = list(df_c.columns)
        col = st.selectbox("Columna con el texto", cols, index=cols.index("texto") if "texto" in cols else 0)
        contexto = st.text_input("Contexto (opcional)",
                                 placeholder="Ej.: entrevistas a estudiantes universitarios sobre estrés")
        ver_codigo(f"""
modelo = cachai.Cliente("{cliente.modelo}"{'' if tipo == 'ollama' else f', tipo="{tipo}"'})
revisada = cachai.corregir_tabla(tabla, "{col}", modelo, contexto={contexto!r},
                                 proyecto="{ss.proyecto}")
print(revisada[["{col}", "texto_corregido", "cambios", "descartados", "dudas"]])
""", "Por cada texto, el modelo propone cambios puntuales (con motivo); el programa aplica solo "
     "los que aparecen tal cual y se parecen a lo oído. Agrega columnas; no toca la original.")
        if not corrector_listo:
            st.warning("El corrector no está disponible: revisa la barra lateral.")
        if st.button("✍️ Revisar con el corrector", type="primary", disabled=not corrector_listo):
            with st.status(f"Revisando con {cliente.modelo}…", expanded=True) as estado:
                barra = st.progress(0.0)
                ss.corregida = corregir_tabla(
                    df_c, col, cliente, contexto, proyecto=ss.proyecto, nombre_datos=nombre_c,
                    progreso=lambda i, n, t: (barra.progress(i / n), st.write(f"{i}/{n}: «{t}…»")))
                estado.update(label="Revisión lista", state="complete")
    if ss.corregida is not None:
        r = ss.corregida
        st.markdown("#### Resultado: revisa y decide")
        st.caption("Edita *texto_corregido* si hace falta. *descartados* = propuestas que el "
                   "programa no aplicó (muy distintas de lo oído, o no encontradas).")
        conteo = r["evaluacion"].value_counts().to_dict()
        st.write(" · ".join(f"**{k}**: {v}" for k, v in conteo.items()))
        editada = st.data_editor(r, use_container_width=True, key="ed_corr",
                                 column_config={"texto_corregido": st.column_config.TextColumn(width="large")})
        descargas(editada, "transcripciones_revisadas", "co")

# ============================================================ COMPARAR MODELOS
with t_cmp:
    st.subheader("🔬 Comparar modelos de Whisper (el cachai clásico)")
    st.markdown("El **mismo audio** con varios modelos, lado a lado: ¿cuál entiende mejor el "
                "castellano chileno? ¿cuánto más lento es? Útil para elegir modelo antes de "
                "transcribir muchas horas.")
    audio_c = st.audio_input("Graba", key="grab_cmp") or st.file_uploader(
        "…o sube un audio", type=[e.strip(".") for e in tr.EXTENSIONES_AUDIO], key="sub_cmp")
    modelos_c = st.multiselect("Modelos", list(tr.MODELOS_WHISPER), ["tiny", "base", "small"])
    ver_codigo(f"""
t = cachai.comparar_modelos("audio.m4a", {modelos_c}, proyecto="{ss.proyecto}")
print(t[["modelo", "segundos_proceso", "texto"]])
""", "Transcribe el mismo audio con cada modelo y devuelve una tabla para compararlos.")
    if st.button("🔬 Comparar", type="primary", disabled=not (audio_c and modelos_c)):
        with st.status("Comparando…", expanded=True) as estado:
            datos_audio = io.BytesIO(audio_c.getvalue())
            t = tr.comparar_modelos(datos_audio, modelos_c, prompt, nombre=getattr(audio_c, "name", "grabacion.wav"),
                                    progreso=lambda i, n, m: st.write(f"{i + 1}/{n}: Whisper {m}…"),
                                    proyecto=ss.proyecto)
            estado.update(label="Comparación lista", state="complete")
        for col_st, (_, f) in zip(st.columns(len(t)), t.iterrows()):
            with col_st:
                st.markdown(f"**{f['modelo']}** · {f['segundos_proceso']} s")
                st.write(f["texto"])

# =================================================================== HISTORIAL
with t_hist:
    st.subheader(f"🗂️ Historial del proyecto «{ss.proyecto}»")
    st.markdown(f"Cada solicitud deja dos archivos en `reg/{ss.proyecto}/` con la fecha y hora de "
                "inicio: un **`_meta.json`** (qué se pidió y cómo: modelo y su versión, parámetros, "
                "huella de cada audio) y un **`_resultado.csv`** (lo que se obtuvo). Los audios no "
                "se copian; se guarda su huella.")
    h = bitacora.historial(ss.proyecto)
    if h.empty:
        st.info("Todavía no hay solicitudes en este proyecto.")
    else:
        st.dataframe(h, hide_index=True, use_container_width=True)
        elegida = st.selectbox("Ver detalle de", h["meta"].tolist())
        sol = bitacora.Solicitud.abrir(bitacora.carpeta_proyecto(ss.proyecto) / elegida)
        c1, c2 = st.columns(2)
        c1.download_button("⬇ meta (.json)", sol.ruta_meta.read_bytes(), sol.ruta_meta.name)
        if sol.ruta_resultado.exists():
            c2.download_button("⬇ resultado (.csv)", sol.ruta_resultado.read_bytes(), sol.ruta_resultado.name)
            st.dataframe(pd.read_csv(sol.ruta_resultado), hide_index=True, use_container_width=True)
        with st.expander("Ver el meta completo"):
            st.json(sol.meta, expanded=False)
        ver_codigo(f"""
from cachai import bitacora
print(bitacora.historial("{ss.proyecto}"))
""", "La bitácora son archivos comunes (JSON y CSV): se abren con cualquier programa.")

# ======================================================================= AYUDA
with t_ayuda:
    with st.expander("🩺 Diagnóstico de este computador", expanded=False):
        icono = {"ok": "✅", "aviso": "⚠️", "falta": "❌", "info": "ℹ️"}
        filas = diagnostico.revisar(modelo_w, cliente)
        st.dataframe(pd.DataFrame([{"": icono[x["estado"]], "Qué": x["area"], "Detalle": x["detalle"],
                                    "Cómo resolverlo": x["como"]} for x in filas]),
                     hide_index=True, use_container_width=True)
        st.caption("Requisitos: `docs/requisitos.md`. Desde una terminal: `uv run cachai estado`.")
    st.markdown((AQUI / "docs" / "ayuda.md").read_text(encoding="utf-8"))
