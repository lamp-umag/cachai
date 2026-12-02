"""cachai: transcribir audios con Whisper en tu computador (y corregir modismos chilenos).

Uso rápido desde Python:

    import cachai

    tabla = cachai.transcribir_archivos(["entrevista1.m4a", "entrevista2.m4a"], modelo="small")
    tabla.to_csv("transcripciones.csv", index=False)       # una fila por audio
    # (queda registrado automáticamente en reg/general/)

    # opcional: revisar modismos chilenos mal oídos con un modelo de lenguaje local (Ollama)
    revisada = cachai.corregir_tabla(tabla, "texto", cachai.Cliente("qwen3:4b"))
"""
from .corregir import corregir_tabla, corregir_texto
from .llm import Cliente, ErrorLLM
from .transcripcion import (MODELO_POR_DEFECTO, MODELOS_WHISPER, PROMPT_CHILENO, comparar_modelos,
                          transcribir, transcribir_archivos)

__version__ = "2.0.0"

__all__ = ["Cliente", "ErrorLLM", "MODELO_POR_DEFECTO", "MODELOS_WHISPER", "PROMPT_CHILENO",
           "comparar_modelos", "corregir_tabla", "corregir_texto", "transcribir",
           "transcribir_archivos"]
