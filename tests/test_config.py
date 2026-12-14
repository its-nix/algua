from pathlib import Path

from algua.config.settings import get_settings


def test_defaults(monkeypatch):
    for var in ("ALGUA_DATA_DIR", "ALGUA_EXCHANGE", "ALGUA_ALERT_CMD"):
        monkeypatch.delenv(var, raising=False)
    s = get_settings()
    assert s.data_dir == Path("data")
    assert s.exchange == "XNYS"
    assert s.alert_cmd is None


def test_env_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ALGUA_EXCHANGE", "CMES")
    monkeypatch.setenv("ALGUA_ALERT_CMD", "notify")
    s = get_settings()
    assert (s.data_dir, s.exchange, s.alert_cmd) == (tmp_path, "CMES", "notify")
