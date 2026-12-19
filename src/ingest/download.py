"""Build a separate, dated market snapshot without changing the research sample."""
import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import requests

from src.dashboard.build_monitor import charts, markdown_table, summary
from src.transform.build_database import READERS, load_observations, populate

LIVE = Path("outputs/live")

ECB = "https://data-api.ecb.europa.eu/service/data/{}?format=csvdata"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
BUNDESBANK = "https://api.statistiken.bundesbank.de/rest/download/{}?format=csv&lang=en"

# name: (source folder, file name, URL)
SERIES = {
    "eurusd": ("ecb", "eurusd.csv", ECB.format("EXR/D.USD.EUR.SP00.A")),
    "ciss_ea": ("ecb", "ciss_ea.csv", ECB.format("CISS/D.U2.Z0Z.4F.EC.SS_CIN.IDX")),
    "bund_10y": (
        "bundesbank",
        "bund_10y.csv",
        BUNDESBANK.format("BBSIS/D.I.ZAR.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A"),
    ),
    "us_10y": ("fred", "us_10y.csv", FRED.format("DGS10")),
    "vix": ("fred", "vix.csv", FRED.format("VIXCLS")),
    "brent": ("fred", "brent.csv", FRED.format("DCOILBRENTEU")),
    "usd_broad": ("fred", "usd_broad.csv", FRED.format("DTWEXBGS")),
}


def download(name, root):
    folder, filename, url = SERIES[name]
    response = requests.get(url, timeout=120)
    response.raise_for_status()
    path = root / folder / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    return [name, str(path.relative_to(root)), url, datetime.now(timezone.utc).isoformat(),
            len(response.content), hashlib.sha256(response.content).hexdigest()]


def refresh(destination=LIVE):
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination) as tmp:
        stage = Path(tmp) / "snapshot"
        raw = stage / "raw"
        records = [download(name, raw) for name in READERS]
        with (raw / "download_log.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["series", "file", "url", "downloaded_utc", "bytes", "sha256"])
            writer.writerows(records)

        with duckdb.connect() as con:
            populate(con, raw, markets_only=True)
            table = summary(con)
            history = load_observations().groupby("series").date.agg(["min", "max", "size"])
            for name, first, last, count in con.sql(
                "SELECT series, min(date), max(date), count(*) FROM observations GROUP BY series"
            ).fetchall():
                start, end, size = history.loc[name]
                if first > start or last < end or count < size:
                    raise ValueError(f"{name}: shorter history than the research snapshot")
            if table.isna().any().any():
                raise ValueError("Incomplete market summary")
            charts(con, stage)
        table.to_excel(stage / "market_monitor.xlsx", sheet_name="monitor")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        (stage / "monitor.md").write_text(
            f"# Market update · {records[-1][3][:10]} UTC\n\n"
            "Changes use log percentages for currencies and oil. Check each observation date. "
            "The broad dollar index starts in 2006.\n\n"
            + markdown_table(table) + "\n\n![Markets](monitor_charts.png)\n"
        )
        final = destination / stamp
        stage.rename(final)
        return final


if __name__ == "__main__":
    print(refresh())
