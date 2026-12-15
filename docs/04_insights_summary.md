# 04 — Executive Insights Summary

**Reporting Scope:** 200 validated active employees across 6 HR & Education departments (`2024-01-01` through `2026-12-15`)  
**Source Metrics:** [`data/processed/verified_metrics.json`](../data/processed/verified_metrics.json)

---

## 1. Organization-Wide Snapshot

- **Active Headcount:** `200` employees (after quarantining `10` duplicate rows and `6` future-dated 2027 hires)
- **Overall Average Base Salary:** `$88,430.00`
- **Total Annual Base Payroll:** `$17,686,000`
- **Total Annual Compensation (Base + Bonus):** `$18,443,500`

---

## 2. Department Salary Benchmarks & Rankings

| Rank | Department | Group | Headcount | Avg Base Salary | Min Salary | Max Salary | Total Base Payroll | Avg Total Comp |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | **Academic Instruction** | Academic | 36 | `$102,388.89` | `$55,000` | `$165,000` | `$3,686,000` | `$105,763.89` |
| 2 | **Educational Technology** | Technology | 34 | `$95,132.35` | `$60,000` | `$172,000` | `$3,234,500` | `$98,367.65` |
| 3 | **Institutional Research** | Analytics | 32 | `$88,531.25` | `$59,500` | `$162,000` | `$2,833,000` | `$91,843.75` |
| 4 | **Finance & Grants** | Administration | 32 | `$87,218.75` | `$54,000` | `$154,500` | `$2,791,000` | `$91,046.88` |
| 5 | **Student Services** | Operations | 36 | `$78,375.00` | `$50,500` | `$137,000` | `$2,821,500` | `$82,777.78` |
| 6 | **Human Resources** | Administration | 30 | `$77,333.33` | `$51,000` | `$117,500` | `$2,320,000` | `$81,966.67` |

### Key Compensation Findings
1. **Academic & Technical Premium:** **Academic Instruction** (`$102,388.89`) and **Educational Technology** (`$95,132.35`) rank `#1` and `#2`, sitting `+15.8%` and `+7.6%` above the organization average (`$88,430.00`). Together, these two departments represent **35.0% of headcount** (`70 / 200`) and **39.1% of base payroll** (`$6,920,500 / $17,686,000`).
2. **Operations & HR Pay Gap:** **Student Services** (`$78,375.00`) and **Human Resources** (`$77,333.33`) have the lowest average salaries—roughly `$24,000`–`$25,000` below Academic Instruction—driven by higher concentration in Junior/Mid advisor and coordinator bands.
3. **Top-End Ceiling:** Educational Technology holds the single highest individual salary (`$172,000`), while Human Resources has the tightest top-end ceiling (`$117,500` max).

---

## 3. Salary Band Distribution

| Salary Band | Headcount | Share of Org | Avg Base Salary |
|---|---:|---:|---:|
| `Band 1: < $60k` | 20 | 10.0% | `$55,125.00` |
| `Band 2: $60k - $84.9k` | 88 | 44.0% | `$71,903.41` |
| `Band 3: $85k - $109.9k` | 51 | 25.5% | `$95,637.25` |
| `Band 4: $110k - $134.9k` | 29 | 14.5% | `$121,344.83` |
| `Band 5: >= $135k` | 12 | 6.0% | `$154,958.33` |

- **Core Compensation Cluster:** Nearly **70% of the workforce (`139 / 200`, 69.5%)** sits in **Band 2 (`$60k–$84.9k`)** and **Band 3 (`$85k–$109.9k`)**.
- **Executive & Senior Concentration:** Only **6.0% (`12` employees)** earn `$135k+` (Band 5), averaging `$154,958.33`.

---

## 4. Monthly Hiring Trends (2024–2026)

- **Annual Hiring Pace:**
  - **2024:** `71` hires (avg `5.9` hires/month; peak in `2024-05` with `11` hires)
  - **2025:** `66` hires (avg `5.5` hires/month; peaks in `2025-04` and `2025-10` with `9` hires each)
  - **2026 (through Dec 15):** `63` hires across 11 active hiring months (peak in `2026-06` with `10` hires and `2026-07` with `9` hires; `0` active hires recorded in `2026-09`)
- **Higher-Salary Late-2026 Cohort:** Hires in `2026-10` (`$111,875.00` avg across 4 hires) and `2026-12` (`$113,250.00` avg across 2 hires) averaged notably above the full-org baseline, reflecting senior technical and leadership hiring.
- **Pipeline / Pending 2027 Offers:** An additional `6` accepted offers (`2027-01` through `2027-06`, totaling `$533,000` base salary) are staged in quarantine and should be tracked in a separate *Future Pipeline* view rather than active payroll.

---

## 5. Recommendations for HR & Finance Leadership

1. **Separate Pipeline Offers from Active Payroll:** Keep the `hire_date <= reporting_date` gate enforced in Oracle (`02_load_data.sql`) and Python (`clean_hr_data.py`) so future-dated 2027 offers never distort active cost-per-headcount metrics.
2. **Enforce Primary-Key Dedup Before BI Refresh:** The 5 conflicting duplicate records carried a `$6,000` salary delta each (`$30,000` total understatement if stale records won); retaining `record_updated_at DESC` protects budget accuracy.
3. **Use `DENSE_RANK()` for Compensation Bands & `RANK()` for Headcount Cutoffs:** With 27 tie groups across departments, compensation committees should use `DENSE_RANK()` when assigning pay tiers and `RANK()` when identifying top-N headcount positions.
