"""Pruebas sin Whisper ni modelo real: `uv run pytest`."""
import json

import pandas as pd

import cachai
from cachai import bitacora, transcripcion
from cachai.corregir import aplicar_cambios, corregir_tabla


class CorrectorFalso(cachai.Cliente):
    def activo(self):
        return True

    def liberar_memoria(self):
        pass

    def chat_json(self, mensajes, esquema, max_tokens=None):
        return {"cambios": [{"original": "cachay", "corregido": "cachai", "motivo": "chilenismo"},
                            {"original": "caleta", "corregido": "mucho", "motivo": "inventado"},
                            {"original": "no está", "corregido": "x", "motivo": "no aparece"}],
                "dudas": [], "evaluacion": "corregida"}


def test_aplicar_cambios_filtra_lo_inventado():
    texto, ok, malos = aplicar_cambios("la pega, cachay, y la micro se demora caleta", [
        {"original": "cachay", "corregido": "cachai", "motivo": ""},
        {"original": "caleta", "corregido": "cachai", "motivo": ""},       # muy distinto
        {"original": "galleta", "corregido": "caleta", "motivo": ""},      # no aparece
    ])
    assert texto == "la pega, cachai, y la micro se demora caleta"
    assert [c["original"] for c in ok] == ["cachay"]
    assert {c["original"] for c in malos} == {"caleta", "galleta"}


def test_confusion_conocida_se_acepta_aunque_no_se_parezca():
    texto, ok, _ = aplicar_cambios("ya pues, vamos", [{"original": "ya pues", "corregido": "ya po",
                                                        "motivo": ""}])
    assert texto == "ya po, vamos" and len(ok) == 1


def test_corregir_tabla_conserva_original_y_registra():
    df = pd.DataFrame({"archivo": ["a.wav", "b.wav"],
                       "texto": ["la pega, cachay, me tiene caleta de cansado", None]})
    r = corregir_tabla(df, "texto", CorrectorFalso("falso"), proyecto="t")
    assert r.loc[0, "texto"] == "la pega, cachay, me tiene caleta de cansado"   # original intacta
    assert r.loc[0, "texto_corregido"] == "la pega, cachai, me tiene caleta de cansado"
    assert "caleta → mucho" in r.loc[0, "descartados"]
    assert r.loc[1, "evaluacion"] == "vacía"
    meta = json.loads(next(bitacora.carpeta_proyecto("t").glob("*_correccion_meta.json")).read_text())
    assert meta["solicitud"]["estado"] == "completa" and "{TRANSCRIPCION}" in meta["prompt"]["usuario_plantilla"]


def test_transcribir_archivos_una_fila_por_audio(tmp_path, monkeypatch):
    def falso(audio, modelo, idioma=None, prompt=None):
        return {"texto": f"hola desde {audio}", "segmentos": [
                    {"inicio": 0, "fin": 1, "texto": "hola", "confianza": -0.1},
                    {"inicio": 1, "fin": 2, "texto": f"desde {audio}", "confianza": -0.3}],
                "duracion": 2.0, "segundos": 0.5, "idioma": "es", "prob_idioma": 0.99}
    monkeypatch.setattr(transcripcion, "transcribir", falso)
    audios = []
    for n in ("a.wav", "b.wav", "c.wav"):
        p = tmp_path / n
        p.write_bytes(n.encode())
        audios.append(p)
    t = transcripcion.transcribir_archivos(audios, "tiny", proyecto="aud")
    assert list(t["archivo"]) == ["a.wav", "b.wav", "c.wav"] and len(t) == 3
    seg = transcripcion.transcribir_archivos(audios, "tiny", por_segmento=True, proyecto="aud")
    assert len(seg) == 6
    h = bitacora.historial("aud")
    assert list(h["tipo"]) == ["transcripcion", "transcripcion"]
    meta = json.loads((bitacora.carpeta_proyecto("aud") / h.iloc[0]["meta"]).read_text())
    assert len(meta["audios"]) == 3 and len(meta["audios"][0]["sha256"]) == 64
    assert meta["parametros"]["temperatura"] == 0.0


def test_diagnostico():
    from cachai import diagnostico
    assert diagnostico.evaluar_whisper("small", 2)[0] == "falta"
    assert all({"area", "estado"} <= set(x) for x in diagnostico.revisar("small"))
