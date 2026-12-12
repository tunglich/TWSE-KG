"""Before/after comparison of SUPPLIES_TO edge weights.

    python3 scripts/kg_share_report.py [--supp data/kg/supplies_to.csv]
        [--out docs/kg_share_weights.md] [--parsed-csv PATH]

"Before" = the old build_kg_matrix (float() on the raw text, 0.5 on failure).
"After"  = lib.kg_share parsing with blank edges at the median parsed share.
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import pandas as pd

from compute_from_csv import supply_edge_weights  # noqa: E402


def legacy_weight(v) -> float:
    s = str(v).strip()
    try:
        w = float(s) / 100.0 if s not in ("", "nan") else 0.5
    except ValueError:
        w = 0.5
    return max(0.05, min(1.0, w))


BINS = [0, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 1.0001]
LABELS = ["=0.05 (floor)", "0.05-0.10", "0.10-0.20", "0.20-0.30", "0.30-0.50", "0.50-0.70", "0.70-1.00"]


def hist(w: pd.Series) -> pd.Series:
    b = pd.cut(w, BINS, labels=LABELS, right=False, include_lowest=True)
    b = b.where(w > 0.05, LABELS[0])
    return b.value_counts().reindex(LABELS, fill_value=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--supp", default=str(ROOT / "data/kg/supplies_to.csv"))
    ap.add_argument("--out", default=str(ROOT / "docs/kg_share_weights.md"))
    ap.add_argument("--parsed-csv", default=None)
    a = ap.parse_args()

    raw = pd.read_csv(a.supp, dtype=str, encoding="utf-8-sig")
    before = raw["share"].map(legacy_weight)
    after_all = supply_edge_weights(raw, dedupe=None)
    after = supply_edge_weights(raw)                       # default: median blank, dedupe max
    after_legacy_blank = supply_edge_weights(raw, blank_weight="legacy")
    if a.parsed_csv:
        after_all.to_csv(a.parsed_csv, index=False, encoding="utf-8-sig")

    nonblank = raw["share"].notna() & (raw["share"].str.strip() != "")
    L = []
    L.append("# SUPPLIES_TO edge weights: before vs after share parsing\n")
    L.append(f"Source: `{Path(a.supp).relative_to(ROOT) if Path(a.supp).is_relative_to(ROOT) else a.supp}`, "
             f"{len(raw):,} rows, {nonblank.sum():,} non-blank `share`.\n")
    L.append("## Parse status\n")
    st = after_all["parse_status"].value_counts()
    L.append("| parse_status | rows | share of non-blank |\n|---|---:|---:|")
    for k, v in st.items():
        pct = "" if k == "blank" else f"{v / nonblank.sum():.1%}"
        L.append(f"| {k} | {v:,} | {pct} |")
    legacy_ok = raw["share"].map(lambda v: _isfloat(v)).sum()
    L.append(f"\nOld code: {legacy_ok} of {nonblank.sum():,} non-blank values parsed by float(); "
             f"the rest fell back to 0.5.\n")
    L.append("Tier labels found: " + ", ".join(f"{k} {v}" for k, v in
             after_all["tier"].value_counts().items()) + "\n")

    def stats(w):
        return (f"{w.mean():.3f}", f"{w.median():.3f}", f"{w.std():.3f}",
                f"{w.quantile(.1):.3f}", f"{w.quantile(.9):.3f}", f"{w.nunique()}")
    L.append("## Weight distribution\n")
    L.append("| variant | edges | mean | median | std | p10 | p90 | distinct |\n|---|---:|---:|---:|---:|---:|---:|---:|")
    L.append("| before (float() fallback 0.5) | {:,} | {} | {} | {} | {} | {} | {} |".format(len(before), *stats(before)))
    L.append("| after, blank = median, no dedupe | {:,} | {} | {} | {} | {} | {} | {} |".format(len(after_all), *stats(after_all.w)))
    L.append("| after, blank = 0.5 (legacy) | {:,} | {} | {} | {} | {} | {} | {} |".format(len(after_legacy_blank), *stats(after_legacy_blank.w)))
    L.append("| **after (default): blank = median, dedupe max** | {:,} | {} | {} | {} | {} | {} | {} |".format(len(after), *stats(after.w)))
    nb = after_all.loc[nonblank.values, "w"]
    L.append("| after, non-blank rows only | {:,} | {} | {} | {} | {} | {} | {} |".format(len(nb), *stats(nb)))
    comp = pd.read_csv(ROOT / "data/kg/companies.csv", dtype=str, encoding="utf-8-sig")
    tk = {t for t in comp["ticker"].astype(str).str.strip() if t.isdigit() and len(t) == 4}
    tw = after[after.source.isin(tk) & after.target.isin(tk) & (after.source != after.target)]
    L.append("| after (default), TW-TW edges that enter the matrix | {:,} | {} | {} | {} | {} | {} | {} |".format(len(tw), *stats(tw.w)))
    L.append("")
    L.append("TW-TW edges (both ends 4-digit TW tickers) by parse_status: " + ", ".join(
        f"{k} {v:,}" for k, v in tw.parse_status.value_counts().items()) + ".\n")
    L.append("## Histogram (all rows, no dedupe)\n")
    hb, ha = hist(before), hist(after_all.w)
    L.append("| weight bin | before | after |\n|---|---:|---:|")
    for k in LABELS:
        L.append(f"| {k} | {hb[k]:,} | {ha[k]:,} |")
    L.append("")
    L.append("## Largest changes (non-blank rows)\n")
    d = after_all.loc[nonblank.values].assign(before=before[nonblank].values)
    d["delta"] = d.w - d.before
    show = d.reindex(d.delta.abs().sort_values(ascending=False).index).head(15)
    L.append("| supplier | customer | share text | before | after |\n|---|---|---|---:|---:|")
    for _, r in show.iterrows():
        L.append(f"| {r.source} {r.source_name} | {r.target} {r.target_name} | {r.share} | {r.before:.2f} | {r.w:.2f} |")
    L.append("")
    L.append("Notes: weight = share_mid/100 clipped to [0.05, 1.0]; tier-only text uses core 0.50 / "
             "major 0.25 / minor 0.03 / potential 0.03 (then the 0.05 floor); not-revenue text "
             "(equity stake, indirect, 0%) uses the floor. Duplicate (source, target) pairs are "
             "collapsed to the largest weight instead of being summed by csr_matrix.")
    Path(a.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


def _isfloat(v):
    try:
        float(str(v).strip()); return str(v).strip() not in ("", "nan")
    except ValueError:
        return False


if __name__ == "__main__":
    main()
