# SUPPLIES_TO edge weights: before vs after share parsing

Source: `data/kg/supplies_to.csv`, 7,377 rows, 3,209 non-blank `share`.

## Parse status

| parse_status | rows | share of non-blank |
|---|---:|---:|
| blank | 4,168 |  |
| point | 2,171 | 67.7% |
| range | 1,001 | 31.2% |
| not_revenue | 17 | 0.5% |
| tier_only | 15 | 0.5% |
| bound | 3 | 0.1% |
| qualitative | 2 | 0.1% |

Old code: 0 of 3,209 non-blank values parsed by float(); the rest fell back to 0.5.

Tier labels found: minor 128, potential 52, core 29, not_revenue 17, major 17

## Weight distribution

| variant | edges | mean | median | std | p10 | p90 | distinct |
|---|---:|---:|---:|---:|---:|---:|---:|
| before (float() fallback 0.5) | 7,377 | 0.500 | 0.500 | 0.000 | 0.500 | 0.500 | 1 |
| after, blank = median, no dedupe | 7,377 | 0.142 | 0.120 | 0.101 | 0.050 | 0.240 | 133 |
| after, blank = 0.5 (legacy) | 6,907 | 0.362 | 0.500 | 0.188 | 0.050 | 0.500 | 133 |
| **after (default): blank = median, dedupe max** | 6,907 | 0.144 | 0.120 | 0.103 | 0.050 | 0.250 | 133 |
| after, non-blank rows only | 3,209 | 0.170 | 0.115 | 0.149 | 0.050 | 0.375 | 133 |
| after (default), TW-TW edges that enter the matrix | 2,873 | 0.135 | 0.120 | 0.065 | 0.120 | 0.165 | 64 |

TW-TW edges (both ends 4-digit TW tickers) by parse_status: blank 2,283, point 530, range 60.

## Histogram (all rows, no dedupe)

| weight bin | before | after |
|---|---:|---:|
| =0.05 (floor) | 0 | 872 |
| 0.05-0.10 | 0 | 336 |
| 0.10-0.20 | 0 | 5,154 |
| 0.20-0.30 | 0 | 460 |
| 0.30-0.50 | 0 | 422 |
| 0.50-0.70 | 7,377 | 89 |
| 0.70-1.00 | 0 | 44 |

## Largest changes (non-blank rows)

| supplier | customer | share text | before | after |
|---|---|---|---:|---:|
| 2348 海悅 | Consumer Home Buyers (購屋大眾) | 約 100% (終端) | 0.50 | 1.00 |
| 2049 上銀 | 300750.SZ CATL (寧德時代) | 約 2-3% (電池) | 0.50 | 0.05 |
| 2049 上銀 | Priv. Dexterity (合作夥伴) | 約 1-2% (AI 機器人) | 0.50 | 0.05 |
| 2049 上銀 | Priv. Medical Clients (醫療) | 約 1-2% (醫療) | 0.50 | 0.05 |
| 3406 玉晶光 | Priv. Vivo/Oppo | 約 1-2% (手機) | 0.50 | 0.05 |
| 2104 國際中橡 | Chemicals Ink/Coatings (油墨塗料) | 約 2-3% (特黑) | 0.50 | 0.05 |
| 2104 國際中橡 | Tech Electronics (電子應用) | 約 1-2% (導電) | 0.50 | 0.05 |
| 2104 國際中橡 | EV/Battery Green Energy (綠能應用) | 約 1-2% (趨勢) | 0.50 | 0.05 |
| 2104 國際中橡 | E-One Moli Battery Materials (電池材料) | 約 2-3% (電池) | 0.50 | 0.05 |
| 2101 南港 | EV Owners EV Tire Market (電動車胎) | 約 3-5% (趨勢) | 0.50 | 0.05 |
| 2101 南港 | Racing Teams Motorsport/Racing (賽車運動) | 約 2-3% (利基) | 0.50 | 0.05 |
| 2101 南港 | Region Central/South America (中南美) | 約 2-3% (輪胎) | 0.50 | 0.05 |
| 2009 第一銅 | Mint Coinage Materials (製幣) | 約 1-2% (應用) | 0.50 | 0.05 |
| 3217 優群 | META Meta (臉書) | 約 2% (Server) | 0.50 | 0.05 |
| 2227 裕日車 | Infiniti Infiniti Buyers (無限車主) | 約 2-4% (豪華) | 0.50 | 0.05 |

Notes: weight = share_mid/100 clipped to [0.05, 1.0]; tier-only text uses core 0.50 / major 0.25 / minor 0.03 / potential 0.03 (then the 0.05 floor); not-revenue text (equity stake, indirect, 0%) uses the floor. Duplicate (source, target) pairs are collapsed to the largest weight instead of being summed by csr_matrix.
