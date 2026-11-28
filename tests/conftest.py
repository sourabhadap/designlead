import pytest

from designlead.config import load_config
from designlead.db import DB


@pytest.fixture
def cfg(tmp_path):
    c = load_config(tmp_path / "missing.toml")  # defaults only
    c["business"]["db_path"] = str(tmp_path / "t.db")
    c["business"]["whatsapp"] = "919800000000"
    return c


@pytest.fixture
def db(cfg):
    d = DB(cfg["business"]["db_path"])
    yield d
    d.close()
