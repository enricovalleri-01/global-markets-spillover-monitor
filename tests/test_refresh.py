import hashlib
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

from src.ingest import download
from src.transform import build_database as db


def test_source_fingerprints():
    log = pd.read_csv("data/raw/download_log.csv").drop_duplicates("file", keep="last")
    assert len(log) == 9
    for row in log.itertuples():
        data = Path(row.file).read_bytes()
        assert len(data) == row.bytes
        assert hashlib.sha256(data).hexdigest() == row.sha256


def test_failed_build_preserves_previous_database(tmp_path, monkeypatch):
    old = tmp_path / "monitor.duckdb"
    old.write_bytes(b"previous")
    monkeypatch.setattr(db, "DB_FILE", old)
    monkeypatch.setattr(db, "populate", Mock(side_effect=ValueError("invalid input")))
    with pytest.raises(ValueError, match="invalid input"):
        db.build()
    assert old.read_bytes() == b"previous"


def test_refresh_isolated_and_validated(tmp_path, monkeypatch):
    payload = {url: (db.RAW / folder / name).read_bytes()
               for folder, name, url in download.SERIES.values()}
    monkeypatch.setattr(download.requests, "get", lambda url, timeout: Mock(content=payload[url]))
    saved = download.refresh(tmp_path)
    assert (saved / "monitor_charts.png").stat().st_size > 0
    table = pd.read_excel(saved / "market_monitor.xlsx", index_col=0)
    assert len(table) == 8
    assert table.loc["us_bund_spread", "last_value"] == pytest.approx(1.68)
    assert table.loc["brent", "change_1y"] == pytest.approx(62.579, abs=0.001)
    url = download.SERIES["us_10y"][2]
    payload[url] = b"observation_date,DGS10\n2026-10-08,5.22\n"
    with pytest.raises(ValueError, match="shorter history"):
        download.refresh(tmp_path)
    payload[url] = b"observation_date,WRONG\n2026-10-08,5.22\n"
    with pytest.raises(ValueError, match="unexpected series"):
        download.refresh(tmp_path)
    assert list(tmp_path.iterdir()) == [saved]
