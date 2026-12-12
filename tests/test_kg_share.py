import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.kg_share import parse_share, share_weight  # noqa: E402


@pytest.mark.parametrize("raw,status,lo,hi,tier", [
    ("約 50-60% (核心)", "range", 50, 60, "core"),
    ("47.5%", "point", 47.5, 47.5, None),
    ("47.5", "point", 47.5, 47.5, None),
    ("約 10% (Auto)", "point", 10, 10, None),
    ("約 1-2% (其他)", "range", 1, 2, "minor"),
    ("4-6% (Est.)", "range", 4, 6, None),
    ("約５～８％（估）", "range", 5, 8, None),
    ("<2%", "bound", 0, 2, None),
    ("重要通路", "tier_only", None, None, "major"),
    ("微量", "tier_only", None, None, "minor"),
    ("預估成長 (馬達)", "tier_only", None, None, "potential"),
    ("不計入營收 (獲利核心)", "not_revenue", None, None, "not_revenue"),
    ("N/A (轉投資)", "not_revenue", None, None, "not_revenue"),
    ("0% (非直接)", "not_revenue", 0, 0, "not_revenue"),
    ("自有品牌銷售", "qualitative", None, None, None),
    ("", "blank", None, None, None),
    (None, "blank", None, None, None),
    (float("nan"), "blank", None, None, None),
])
def test_parse(raw, status, lo, hi, tier):
    p = parse_share(raw)
    assert p.parse_status == status
    assert p.share_low == lo and p.share_high == hi
    assert p.tier == tier


def test_china_is_not_na():
    assert parse_share("約 10% (China)").tier is None
    assert parse_share("約 5% (NAND)").tier is None


def test_flags():
    p = parse_share("約 5-8% (估)")
    assert p.approx and p.estimated and p.qualifier == "估" and p.share_mid == 6.5


def test_weights():
    assert share_weight(parse_share("約 50-60% (核心)")) == pytest.approx(0.55)
    assert share_weight(parse_share("")) == pytest.approx(0.10)
    assert share_weight(parse_share(""), blank_weight=0.5) == pytest.approx(0.5)
    assert share_weight(parse_share("約 1% (其他)")) == pytest.approx(0.05)  # floor
    assert share_weight(parse_share("重要通路")) == pytest.approx(0.25)
    assert share_weight(parse_share("N/A (轉投資)")) == pytest.approx(0.05)


def test_empty_column_has_schema():
    from lib.kg_share import parse_share_column
    df = parse_share_column([])
    assert "parse_status" in df.columns and len(df) == 0


def test_supply_edge_weights_empty_and_dedupe():
    import pandas as pd
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from compute_from_csv import supply_edge_weights
    empty = pd.DataFrame(columns=["source", "target", "share"])
    assert len(supply_edge_weights(empty)) == 0
    dup = pd.DataFrame({"source": ["1101", "1101"], "target": ["2330", "2330"],
                        "share": ["約 6%", None]})
    out = supply_edge_weights(dup)
    assert len(out) == 1 and out["w"].iloc[0] == pytest.approx(0.06)
