"""
La aplicación no debe arrancar con secretos ausentes o débiles
(antes usaba claves fijas publicadas en el repositorio).
"""
import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_sin_secret_key_no_arranca(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None)


def test_sin_clave_maestra_no_arranca(monkeypatch):
    monkeypatch.delenv("MASTER_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError, match="MASTER_SECRET_KEY"):
        Settings(_env_file=None)


def test_secret_key_corta_se_rechaza(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "corta")
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None)
