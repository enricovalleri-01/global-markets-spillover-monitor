"""Post-baseline sensitivity checks. Each omission refits HAC in event order."""
from pathlib import Path

import duckdb
import pandas as pd

from .local_projections import DB_FILE, MAIN_HORIZONS, build_panel, estimate, load


def common_sample(panel):
    main = panel[panel.h.isin(MAIN_HORIZONS)]
    paired = main.dropna(subset=["mps_orth_bp", "mps_bp"])
    cases = [
        ("orth_common", paired, "mps_orth_bp"),
        ("raw_common", paired, "mps_bp"),
        ("raw_all", main, "mps_bp"),
    ]
    return pd.concat([estimate(data, shock).assign(specification=label)
                      for label, data, shock in cases], ignore_index=True)


def leave_one_out(panel):
    main = panel[panel.h.isin(MAIN_HORIZONS)].dropna(subset=["mps_orth_bp"])
    rows = []
    for (series, h), group in main.groupby(["series", "h"]):
        fits = []
        for date in group.date:
            fit = estimate(group[group.date != date]).iloc[0]
            fits.append((date, fit.beta, fit.p_value))
        omitted = pd.DataFrame(fits, columns=["date", "beta", "p"])
        rows.append(dict(
            series=series, h=h, refits=len(fits),
            beta_min=omitted.beta.min(), beta_max=omitted.beta.max(),
            p_min=omitted.p.min(), p_max=omitted.p.max(),
            omitted_at_min_p=omitted.loc[omitted.p.idxmin(), "date"],
            omitted_at_max_p=omitted.loc[omitted.p.idxmax(), "date"],
            significant_10pct=int((omitted.p < 0.1).sum()),
        ))
    return pd.DataFrame(rows)


def main():
    with duckdb.connect(DB_FILE, read_only=True) as con:
        panel = build_panel(*load(con), horizons=MAIN_HORIZONS)
    out = Path("outputs/tables")
    out.mkdir(parents=True, exist_ok=True)
    for name, check in [("common_sample", common_sample), ("leave_one_out", leave_one_out)]:
        check(panel).to_csv(out / f"{name}.csv", index=False, float_format="%.6f")


if __name__ == "__main__":
    main()
