import pytest


@pytest.fixture(autouse=True)
def reg_temporal(tmp_path, monkeypatch):
    """Cada prueba escribe su bitácora en una carpeta temporal."""
    monkeypatch.setenv("CACHAI_REG", str(tmp_path / "reg"))
