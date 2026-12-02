"""Línea de comandos de cachai.

Ejemplos (desde la carpeta del proyecto):

    uv run cachai estado                                   # ¿qué falta? ¿qué modelo conviene?
    uv run cachai transcribir entrevista.m4a               # un audio
    uv run cachai transcribir carpeta_audios/ --exportar transcripciones.csv   # una fila por audio
    uv run cachai transcribir carpeta_audios/ --segmentos  # una fila por frase
    uv run cachai transcribir carpeta_audios/ --corregir   # + corrector chileno (Ollama)
    uv run cachai comparar entrevista.m4a --modelos tiny base small   # ¿qué Whisper entiende mejor?
    uv run cachai corregir transcripciones.csv --columna texto
    uv run cachai historial

Todo queda registrado en reg/<proyecto>/ (fecha-hora_tipo_meta.json + _resultado.csv).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import bitacora, diagnostico, transcripcion as tr
from .corregir import corregir_tabla
from .datos import leer_tabla
from .llm import MODELO_POR_DEFECTO as LLM_POR_DEFECTO, TIPOS, Cliente, ErrorLLM


def _barra(i, n, texto=""):
    ancho = 30
    lleno = int(ancho * i / n) if n else ancho
    print(f"\r[{'#' * lleno}{'.' * (ancho - lleno)}] {i}/{n} {texto[:40]:<40}", end="", flush=True)
    if i == n:
        print()


def _audios(entradas: list[str]) -> list[Path]:
    archivos = []
    for e in entradas:
        p = Path(e)
        if p.is_dir():
            archivos += sorted(x for x in p.iterdir() if x.suffix.lower() in tr.EXTENSIONES_AUDIO)
        elif p.exists():
            archivos.append(p)
        else:
            raise FileNotFoundError(f"No existe: {e}")
    if not archivos:
        raise FileNotFoundError("No encontré audios (" + ", ".join(tr.EXTENSIONES_AUDIO) + ").")
    return archivos


def _cliente(a) -> Cliente:
    c = Cliente(modelo=a.llm, tipo=a.servidor)
    if a.url:
        c.url = a.url.rstrip("/")
    if not c.es_local:
        print("⚠️  Corrector en la nube: el texto de las transcripciones saldrá de este computador.",
              file=sys.stderr)
    return c


def _registro(df) -> str:
    m = df.attrs.get("archivo_meta")
    return f"\n  registro:  {m}\n  resultado: {m.replace('_meta.json', '_resultado.csv')}" if m else ""


def cmd_estado(a):
    print(diagnostico.como_texto(diagnostico.revisar(a.whisper, _cliente(a))))
    print("\nModelos de Whisper:")
    for m, d in tr.MODELOS_WHISPER.items():
        estado, _ = diagnostico.evaluar_whisper(m)
        nota = {"falta": "  (no realista aquí)", "aviso": "  (lento aquí)"}.get(estado, "")
        print(f"  {m:<15} {d}{nota}")
    print("\nRequisitos: docs/requisitos.md")
    return 0


def cmd_transcribir(a):
    archivos = _audios(a.entradas)
    estado, msg = diagnostico.evaluar_whisper(a.whisper)
    if estado in ("falta", "aviso"):
        print(f"! {msg}")
    print(f"Transcribiendo {len(archivos)} audio(s) con Whisper {a.whisper} "
          f"(la primera vez se descarga el modelo)...")
    df = tr.transcribir_archivos(archivos, a.whisper, a.segmentos,
                                 None if a.sin_prompt else (a.prompt or tr.PROMPT_CHILENO),
                                 progreso=_barra, proyecto=a.proyecto)
    if a.corregir:
        print(f"Revisando con el corrector chileno ({a.llm})...")
        df = corregir_tabla(df, "texto", _cliente(a), a.contexto or "", progreso=_barra,
                            proyecto=a.proyecto, nombre_datos="transcripcion")
    for _, f in df.head(5).iterrows():
        print(f"· {f['archivo']}: {f.get('texto_corregido', f['texto'])}")
    if a.exportar:
        Path(a.exportar).parent.mkdir(parents=True, exist_ok=True)
        df.to_excel(a.exportar, index=False) if a.exportar.endswith(".xlsx") else df.to_csv(a.exportar, index=False)
        print(f"✓ Exportado: {a.exportar}")
    print(f"✓ {len(df)} filas." + _registro(df))
    return 0


def cmd_comparar(a):
    audio = _audios([a.audio])[0]
    print(f"Comparando {', '.join(a.modelos)} con {audio.name}...")
    t = tr.comparar_modelos(str(audio), a.modelos, None if a.sin_prompt else tr.PROMPT_CHILENO,
                            nombre=audio.name, progreso=_barra, proyecto=a.proyecto)
    for _, f in t.iterrows():
        print(f"\n[{f['modelo']}] {f['segundos_proceso']} s\n  {f['texto']}")
    return 0


def cmd_corregir(a):
    df = leer_tabla(a.tabla)
    print(f"Revisando {len(df)} transcripciones de '{a.columna}' con {a.llm}...")
    r = corregir_tabla(df, a.columna, _cliente(a), a.contexto or "", progreso=_barra,
                       proyecto=a.proyecto, nombre_datos=Path(a.tabla).name)
    print(r["evaluacion"].value_counts().to_string())
    for _, f in r[r["cambios"] != ""].head(10).iterrows():
        print(f"· {f['cambios']}")
    if a.exportar:
        r.to_csv(a.exportar, index=False)
        print(f"✓ Exportado: {a.exportar}")
    print("✓ Listo. Revisa los cambios antes de usarlos." + _registro(r))
    return 0


def cmd_historial(a):
    h = bitacora.historial(a.proyecto)
    print(h.to_string(index=False) if not h.empty else "Sin solicitudes todavía.")
    return 0


def main(argv=None):
    comun = argparse.ArgumentParser(add_help=False)
    comun.add_argument("--proyecto", help="la bitácora va a reg/<proyecto>/ (por defecto 'general')")
    comun.add_argument("--whisper", default=tr.MODELO_POR_DEFECTO, choices=list(tr.MODELOS_WHISPER),
                       help=f"modelo de Whisper (por defecto {tr.MODELO_POR_DEFECTO})")
    comun.add_argument("--llm", default=LLM_POR_DEFECTO,
                       help=f"modelo de lenguaje del corrector (por defecto {LLM_POR_DEFECTO})")
    comun.add_argument("--servidor", choices=list(TIPOS), default="ollama",
                       help="proveedor del corrector: ollama (local) o uno en la nube")
    comun.add_argument("--url", help="dirección del servidor del corrector")

    p = argparse.ArgumentParser(prog="cachai", description="Transcribir audios con Whisper "
                                "(y corregir modismos chilenos).",
                                epilog="Ayuda de cada comando: uv run cachai COMANDO --help")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMANDO")

    def comando(nombre, ayuda, f):
        s = sub.add_parser(nombre, help=ayuda, parents=[comun])
        s.set_defaults(f=f)
        return s

    comando("estado", "Diagnóstico: ¿qué falta? ¿qué Whisper es realista aquí?", cmd_estado)
    s = comando("transcribir", "Transcribir uno o varios audios (o carpetas)", cmd_transcribir)
    s.add_argument("entradas", nargs="+", help="archivos de audio o carpetas")
    s.add_argument("--segmentos", action="store_true", help="una fila por frase (en vez de por audio)")
    s.add_argument("--sin-prompt", action="store_true", help="no usar el vocabulario chileno")
    s.add_argument("--prompt", help="vocabulario/contexto propio para Whisper")
    s.add_argument("--corregir", action="store_true", help="pasar el corrector chileno al final")
    s.add_argument("--contexto", help="contexto para el corrector (de qué trata la grabación)")
    s.add_argument("--exportar", help="además, guardar en este CSV o .xlsx")
    s = comando("comparar", "El mismo audio con varios modelos de Whisper, lado a lado", cmd_comparar)
    s.add_argument("audio")
    s.add_argument("--modelos", nargs="+", default=["tiny", "base", "small"])
    s.add_argument("--sin-prompt", action="store_true")
    s = comando("corregir", "Corrector chileno sobre una tabla de transcripciones", cmd_corregir)
    s.add_argument("tabla")
    s.add_argument("--columna", default="texto")
    s.add_argument("--contexto")
    s.add_argument("--exportar")
    comando("historial", "Ver lo que se ha hecho en un proyecto", cmd_historial)

    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    a = p.parse_args(argv)
    try:
        return a.f(a)
    except (ErrorLLM, ValueError, KeyError, FileNotFoundError) as e:
        print(f"\n✗ {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n⏸  Detenido. Lo ya transcrito quedó en reg/ (ver: uv run cachai historial).",
              file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
