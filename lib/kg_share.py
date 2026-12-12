"""Parse the free-text ``share`` column of the SUPPLIES_TO edge list.

The ``share`` column in ``data/kg/supplies_to.csv`` is documented as a float,
but every non-blank value is free text written by analysts or an LLM, e.g.::

    "約 50-60% (核心)"   "47.5%"   "約 10% (Auto)"   "重要通路"   "不計入營收 (獲利核心)"

A plain ``float()`` fails on all of them, so the old ``build_kg_matrix`` gave
every supply edge the default weight 0.5.  This module turns each value into
structured fields:

=============  ==============================================================
share_low      lower bound in percent (``None`` if no number)
share_high     upper bound in percent (equal to share_low for a point value)
share_mid      midpoint in percent
approx         the text says 約/近/逾/~ or similar
estimated      the qualifier says 估 / Est. / Estimated
qualifier      text inside the trailing parentheses (segment, tier, ...)
tier           core / major / minor / potential / not_revenue / None
parse_status   point / range / bound / tier_only / qualitative /
               not_revenue / blank / unparsed
=============  ==============================================================

``share_weight`` maps a parse result to an edge weight in [floor, cap].
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, asdict
from typing import Iterable, Optional

import pandas as pd

# ── tier vocabulary ─────────────────────────────────────────────────────────
# Checked in this order; the first match wins.  ``not_revenue`` comes first so
# "不計入營收 (獲利核心)" is not read as a core customer.
_TIER_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("not_revenue", re.compile(r"不計入營收|\bN/A\b|轉投資|非直接|\bNot Direct\b|包含於", re.I)),
    ("core",        re.compile(r"核心|主力|最大|唯一|獨家|\bCore\b|\bKey\b", re.I)),
    ("major",       re.compile(r"主要|重要|大客戶|\bMajor\b|\bMain\b", re.I)),
    ("potential",   re.compile(r"潛力|潛在|成長中|預估成長|高成長|未來|樣品|研發|試產|送樣|"
                               r"\b(?:Potential|New|Pilot|Future)\b", re.I)),
    ("minor",       re.compile(r"次要|其他|其它|微量|少量|零星|各類|\b(?:Others?|Minor)\b", re.I)),
]

# Default weights (fraction of revenue) for a value that names a tier but no number.
DEFAULT_TIER_WEIGHTS: dict[str, float] = {
    "core": 0.50,
    "major": 0.25,
    "minor": 0.03,
    "potential": 0.03,
}

_NUM = r"(\d+(?:\.\d+)?)"
_RANGE_RE = re.compile(_NUM + r"\s*%?\s*(?:-|~|–|—|至|到)\s*" + _NUM + r"\s*%")
_BOUND_RE = re.compile(r"(<|>|≤|≥|<=|>=|低於|小於|不到|未滿|高於|大於|超過|逾|以上|以下)\s*" + _NUM + r"\s*%"
                       r"|" + _NUM + r"\s*%\s*(以上|以下|以內|\+)")
_POINT_RE = re.compile(_NUM + r"\s*%")
_BARE_NUM_RE = re.compile(r"^\s*" + _NUM + r"\s*$")
_APPROX_RE = re.compile(r"約|近|逾|大約|左右|~|≈|approx", re.I)
_EST_RE = re.compile(r"估|Est\.?|Estimated", re.I)
_PAREN_RE = re.compile(r"\(([^)]*)\)\s*$")

_UPPER_WORDS = ("<", "≤", "<=", "低於", "小於", "不到", "未滿", "以下", "以內")


@dataclass
class ShareParse:
    raw: str
    share_low: Optional[float] = None
    share_high: Optional[float] = None
    share_mid: Optional[float] = None
    approx: bool = False
    estimated: bool = False
    qualifier: str = ""
    tier: Optional[str] = None
    parse_status: str = "blank"

    def as_dict(self) -> dict:
        return asdict(self)


def _normalise(text: str) -> str:
    # NFKC folds full-width digits, ％, （） and ～ to ASCII.
    return unicodedata.normalize("NFKC", text).strip()


def _detect_tier(text: str) -> Optional[str]:
    for name, pat in _TIER_PATTERNS:
        if pat.search(text):
            return name
    return None


def parse_share(value) -> ShareParse:
    """Parse one raw ``share`` cell."""
    if value is None or (isinstance(value, float) and value != value):
        return ShareParse(raw="")
    raw = str(value)
    text = _normalise(raw)
    if text == "" or text.lower() in ("nan", "none"):
        return ShareParse(raw=raw)

    p = ShareParse(raw=raw)
    m = _PAREN_RE.search(text)
    p.qualifier = m.group(1).strip() if m else ""
    p.approx = bool(_APPROX_RE.search(text))
    p.estimated = bool(_EST_RE.search(text))
    p.tier = _detect_tier(text)

    # Bare number (the documented float format): "47.5" means 47.5 %.
    bm = _BARE_NUM_RE.match(text)
    if bm:
        v = float(bm.group(1))
        p.share_low = p.share_high = p.share_mid = v
        p.parse_status = "point"
        return p

    rm = _RANGE_RE.search(text)
    if rm:
        lo, hi = sorted((float(rm.group(1)), float(rm.group(2))))
        p.share_low, p.share_high = lo, hi
        p.share_mid = (lo + hi) / 2
        p.parse_status = "range"
    else:
        bm = _BOUND_RE.search(text)
        if bm:
            word = bm.group(1) or bm.group(4)
            v = float(bm.group(2) or bm.group(3))
            if word in _UPPER_WORDS:
                p.share_low, p.share_high = 0.0, v
                p.share_mid = v / 2
            else:
                # lower bound: assume the true value sits a little above it
                p.share_low, p.share_high = v, min(100.0, v * 1.25)
                p.share_mid = (p.share_low + p.share_high) / 2
            p.parse_status = "bound"
        else:
            pm = _POINT_RE.search(text)
            if pm:
                v = float(pm.group(1))
                p.share_low = p.share_high = p.share_mid = v
                p.parse_status = "point"

    if p.share_mid is not None:
        if p.share_mid > 100:
            p.share_low = p.share_high = p.share_mid = None
            p.parse_status = "unparsed"
        elif p.tier == "not_revenue" and p.share_mid > 0:
            # e.g. "0% (非直接)" stays not_revenue; a positive number wins over the word
            p.tier = None
        elif p.share_mid == 0:
            p.parse_status = "not_revenue"
            p.tier = "not_revenue"
        return p

    if p.tier == "not_revenue":
        p.parse_status = "not_revenue"
    elif p.tier is not None:
        p.parse_status = "tier_only"
    elif re.search(r"\d", text):
        p.parse_status = "unparsed"
    else:
        p.parse_status = "qualitative"
    return p


def share_weight(p: ShareParse, *, blank_weight: float = 0.10,
                 tier_weights: Optional[dict[str, float]] = None,
                 not_revenue_weight: Optional[float] = None,
                 floor: float = 0.05, cap: float = 1.0) -> float:
    """Edge weight (fraction, clipped to [floor, cap]) for one parse result.

    * numeric values use share_mid / 100
    * tier-only values use ``tier_weights``
    * not-revenue values (equity stakes, indirect, 0 %) use ``not_revenue_weight``
      (default: ``floor``)
    * blank, unparsed and qualitative values use ``blank_weight``
    """
    tw = DEFAULT_TIER_WEIGHTS if tier_weights is None else tier_weights
    if p.share_mid is not None and p.parse_status in ("point", "range", "bound"):
        w = p.share_mid / 100.0
    elif p.parse_status == "not_revenue":
        w = floor if not_revenue_weight is None else not_revenue_weight
    elif p.parse_status in ("tier_only",) and p.tier in tw:
        w = tw[p.tier]
    elif p.parse_status == "qualitative" and p.tier in tw:
        w = tw[p.tier]
    else:
        w = blank_weight
    return max(floor, min(cap, w))


def parse_share_column(values: Iterable) -> pd.DataFrame:
    """Parse a column of raw share values into a DataFrame of structured fields."""
    cols = list(ShareParse(raw="").as_dict().keys())
    return pd.DataFrame([parse_share(v).as_dict() for v in values], columns=cols)


def median_parsed_share(parsed: pd.DataFrame) -> float:
    """Median numeric share (as a fraction) among rows that carry a positive number."""
    s = parsed.loc[parsed["parse_status"].isin(["point", "range", "bound"]), "share_mid"]
    s = s[s > 0]
    return float(s.median() / 100.0) if len(s) else 0.10
