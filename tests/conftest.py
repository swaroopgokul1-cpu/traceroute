"""Every test uses the sample data in tools/, never your real .env."""
from pathlib import Path

import pytest
from dotenv import dotenv_values

from tools import reset_evidence

DEV_ENV = Path(__file__).resolve().parent.parent / "tools" / "dev" / "dev.env"


@pytest.fixture(autouse=True)
def sample_settings(monkeypatch):
    for key, value in dotenv_values(DEV_ENV).items():
        monkeypatch.setenv(key, value)
    reset_evidence()
