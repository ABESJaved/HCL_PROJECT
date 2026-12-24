"""Generate an interactive standalone HTML dashboard preview in powerbi/dashboard_preview.html
using the actual cleaned HR dataset so slicers, drill-down, salary bands,
RANK vs DENSE_RANK ties, and monthly hiring trends are 100% live and accurate.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from exceptions import SchemaValidationError
from io_utils import load_csv_rows

_PREVIEW_COLUMNS = (
    "employee_id",
    "full_name",
    "department_name",
    "job_level",
    "employment_type",
    "hire_date",
    "hire_year_month",
    "base_salary",
    "total_compensation",
    "salary_band_label",
)

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Salary &amp; Hiring Trends by Department — Interactive BI Preview</title>
<style>
  :root {
    --bg: #0f172a;
    --panel: #1e293b;
    --panel-alt: #263449;
    --border: #334155;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --accent-2: #818cf8;
    --green: #34d399;
    --amber: #fbbf24;
    --rose: #fb7185;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.45;
  }
  header {
    padding: 18px 28px;
    background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
  }
  header h1 { margin: 0; font-size: 1.25rem; font-weight: 700; }
  header p { margin: 2px 0 0; font-size: 0.85rem; color: var(--muted); }
  .badge {
    background: rgba(56, 189, 248, 0.14);
    color: var(--accent);
    border: 1px solid rgba(56, 189, 248, 0.35);
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
  }
  .container { max-width: 1380px; margin: 0 auto; padding: 20px 24px 40px; }
  .slicers {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 12px;
    margin-bottom: 18px;
    background: var(--panel);
    padding: 14px;
    border-radius: 10px;
    border: 1px solid var(--border);
  }
  .slicer label {
    display: block;
    font-size: 0.74rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--muted);
    margin-bottom: 5px;
    font-weight: 600;
  }
  .slicer select, .slicer button {
    width: 100%;
    padding: 7px 10px;
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    font-size: 0.86rem;
  }
  .slicer button {
    background: rgba(56, 189, 248, 0.16);
    border-color: rgba(56, 189, 248, 0.4);
    color: var(--accent);
    cursor: pointer;
    font-weight: 600;
    margin-top: 19px;
  }
  .slicer button:hover { background: rgba(56, 189, 248, 0.28); }
  .kpis {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 14px;
    margin-bottom: 18px;
  }
  .kpi {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }
  .kpi .label { font-size: 0.78rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .kpi .val { font-size: 1.55rem; font-weight: 700; margin-top: 4px; color: var(--text); }
  .kpi .sub { font-size: 0.78rem; color: var(--green); margin-top: 2px; }
  .grid-2 {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(460px, 1fr));
    gap: 16px;
    margin-bottom: 18px;
  }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px 18px;
  }
  .card h2 {
    margin: 0 0 4px;
    font-size: 1rem;
    font-weight: 600;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .card .subtitle { margin: 0 0 14px; font-size: 0.8rem; color: var(--muted); }
  .bar-row {
    display: grid;
    grid-template-columns: 170px 1fr 92px;
    align-items: center;
    gap: 10px;
    margin-bottom: 9px;
    cursor: pointer;
  }
  .bar-row:hover .bar-label { color: var(--accent); }
  .bar-label { font-size: 0.83rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .bar-track { background: var(--bg); height: 22px; border-radius: 6px; overflow: hidden; border: 1px solid var(--border); }
  .bar-fill { height: 100%; background: linear-gradient(90deg, #38bdf8, #818cf8); border-radius: 5px; transition: width 0.25s ease; }
  .bar-val { font-size: 0.82rem; font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }
  .stacked-row {
    display: grid;
    grid-template-columns: 170px 1fr 48px;
    align-items: center;
    gap: 10px;
    margin-bottom: 10px;
  }
  .stacked-track {
    display: flex;
    height: 22px;
    background: var(--bg);
    border-radius: 6px;
    overflow: hidden;
    border: 1px solid var(--border);
  }
  .legend { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; font-size: 0.76rem; color: var(--muted); }
  .legend-item { display: flex; align-items: center; gap: 5px; }
  .dot { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }
  table { width: 100%; border-collapse: collapse; font-size: 0.82rem; }
  th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }
  th { color: var(--muted); font-weight: 600; font-size: 0.76rem; text-transform: uppercase; letter-spacing: 0.04em; }
  td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
  tr.tie-diff { background: rgba(251, 191, 36, 0.08); }
  .pill {
    display: inline-block;
    padding: 2px 7px;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
  }
  .pill-tie { background: rgba(251, 191, 36, 0.2); color: var(--amber); }
  .scroll-table { max-height: 320px; overflow-y: auto; }
  svg.chart { width: 100%; height: 230px; display: block; }
  .drill-hint { font-size: 0.75rem; color: var(--accent); font-weight: 500; }
</style>
</head>
<body>
<header>
  <div>
    <h1>Salary &amp; Hiring Trends by Department (HR &amp; Education)</h1>
    <p>Interactive Power BI Layout Preview &mdash; Verified Star-Schema Dataset (As of __AS_OF_DATE__; 16 DQ rows quarantined)</p>
  </div>
  <span class="badge">200 Active Records &bull; RANK vs DENSE_RANK Verified</span>
</header>

<div class="container">
  <div class="slicers">
    <div class="slicer">
      <label for="fDept">Department (Click bars to drill)</label>
      <select id="fDept"><option value="ALL">All Departments</option></select>
    </div>
    <div class="slicer">
      <label for="fLevel">Job Level</label>
      <select id="fLevel"><option value="ALL">All Job Levels</option></select>
    </div>
    <div class="slicer">
      <label for="fType">Employment Type</label>
      <select id="fType"><option value="ALL">All Types</option></select>
    </div>
    <div class="slicer">
      <label for="fYear">Hire Year</label>
      <select id="fYear"><option value="ALL">All Years (2024–2026)</option></select>
    </div>
    <div class="slicer">
      <button id="btnReset" type="button">Reset All Slicers</button>
    </div>
  </div>

  <div class="kpis">
    <div class="kpi"><div class="label">Active Headcount</div><div class="val" id="kHeadcount">-</div><div class="sub">Validated active employees</div></div>
    <div class="kpi"><div class="label">Avg Base Salary</div><div class="val" id="kAvgSalary">-</div><div class="sub" id="kMedSalary">Median: -</div></div>
    <div class="kpi"><div class="label">Total Base Payroll</div><div class="val" id="kPayroll">-</div><div class="sub" id="kTotalComp">Total Comp: -</div></div>
    <div class="kpi"><div class="label">Salary Tie Divergence</div><div class="val" id="kTies">-</div><div class="sub">Rows where RANK &ne; DENSE_RANK</div></div>
  </div>

  <div class="grid-2">
    <div class="card">
      <h2>
        <span id="deptChartTitle">Average Base Salary by Department</span>
        <span class="drill-hint" id="drillHint">Click a bar to drill into Job Levels</span>
      </h2>
      <p class="subtitle">Ranked descending by average base salary (click again or Reset to return)</p>
      <div id="deptBars"></div>
    </div>

    <div class="card">
      <h2>Salary Band Distribution by Department</h2>
      <p class="subtitle">Headcount mix across 5 standardized compensation bands</p>
      <div class="legend" id="bandLegend"></div>
      <div id="bandBars"></div>
    </div>
  </div>

  <div class="grid-2">
    <div class="card">
      <h2>Monthly Hiring Trend (2024&ndash;2026)</h2>
      <p class="subtitle">Bars: monthly hires &bull; Line: cumulative validated headcount</p>
      <svg class="chart" id="trendSvg" viewBox="0 0 640 230" preserveAspectRatio="none"></svg>
    </div>

    <div class="card">
      <h2>Within-Department Salary Ranks (RANK vs DENSE_RANK)</h2>
      <p class="subtitle">Highlighted rows show gap vs gapless ranking divergence from salary ties</p>
      <div class="scroll-table">
        <table>
          <thead>
            <tr>
              <th>Employee</th>
              <th>Department</th>
              <th class="num">Salary</th>
              <th class="num">RANK</th>
              <th class="num">DENSE</th>
            </tr>
          </thead>
          <tbody id="rankTbody"></tbody>
        </table>
      </div>
    </div>
  </div>
</div>

<script>
const RAW_DATA = __DATA_JSON__;

const BAND_COLORS = {
  "Band 1: < $60k": "#38bdf8",
  "Band 2: $60k - $84.9k": "#818cf8",
  "Band 3: $85k - $109.9k": "#34d399",
  "Band 4: $110k - $134.9k": "#fbbf24",
  "Band 5: >= $135k": "#fb7185"
};
const BAND_ORDER = Object.keys(BAND_COLORS);

const fmtMoney = (n) => "$" + Math.round(n).toLocaleString("en-US");
const fmtMoney2 = (n) => "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const escHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
));

function populateSelect(id, values) {
  const sel = document.getElementById(id);
  values.forEach(v => {
    const opt = document.createElement("option");
    opt.value = v;
    opt.textContent = v;
    sel.appendChild(opt);
  });
}

populateSelect("fDept", [...new Set(RAW_DATA.map(d => d.department_name))].sort());
populateSelect("fLevel", ["Junior", "Mid", "Senior", "Lead", "Director"]);
populateSelect("fType", [...new Set(RAW_DATA.map(d => d.employment_type))].sort());
populateSelect("fYear", [...new Set(RAW_DATA.map(d => d.hire_date.slice(0, 4)))].sort());

function computeDeptRanks(rows) {
  const byDept = {};
  rows.forEach(r => {
    (byDept[r.department_name] ||= []).push(r);
  });
  const ranked = [];
  Object.entries(byDept).forEach(([dept, list]) => {
    list.sort((a, b) => b.base_salary - a.base_salary || a.employee_id.localeCompare(b.employee_id));
    const distinct = [...new Set(list.map(x => x.base_salary))].sort((a, b) => b - a);
    const denseMap = Object.fromEntries(distinct.map((s, i) => [s, i + 1]));
    let lastSal = null, curRank = 0;
    list.forEach((r, idx) => {
      if (r.base_salary !== lastSal) { curRank = idx + 1; lastSal = r.base_salary; }
      ranked.push({ ...r, rank: curRank, dense_rank: denseMap[r.base_salary] });
    });
  });
  return ranked;
}

function render() {
  const fDept = document.getElementById("fDept").value;
  const fLevel = document.getElementById("fLevel").value;
  const fType = document.getElementById("fType").value;
  const fYear = document.getElementById("fYear").value;

  const filtered = RAW_DATA.filter(r =>
    (fDept === "ALL" || r.department_name === fDept) &&
    (fLevel === "ALL" || r.job_level === fLevel) &&
    (fType === "ALL" || r.employment_type === fType) &&
    (fYear === "ALL" || r.hire_date.startsWith(fYear))
  );

  const ranked = computeDeptRanks(filtered);
  const hc = filtered.length;
  const sumSal = filtered.reduce((a, b) => a + b.base_salary, 0);
  const sumComp = filtered.reduce((a, b) => a + b.total_compensation, 0);
  const sortedSals = filtered.map(r => r.base_salary).sort((a, b) => a - b);
  const med = hc ? (hc % 2 ? sortedSals[(hc - 1) / 2] : (sortedSals[hc / 2 - 1] + sortedSals[hc / 2]) / 2) : 0;
  const divergent = ranked.filter(r => r.rank !== r.dense_rank).length;

  document.getElementById("kHeadcount").textContent = hc.toLocaleString();
  document.getElementById("kAvgSalary").textContent = hc ? fmtMoney2(sumSal / hc) : "$0.00";
  document.getElementById("kMedSalary").textContent = "Median: " + fmtMoney(med);
  document.getElementById("kPayroll").textContent = fmtMoney(sumSal);
  document.getElementById("kTotalComp").textContent = "Total Comp: " + fmtMoney(sumComp);
  document.getElementById("kTies").textContent = divergent.toLocaleString();

  // Drill-down bar chart: Department or Job Level if single Dept selected
  const isDrill = fDept !== "ALL";
  document.getElementById("deptChartTitle").textContent = isDrill
    ? `Drill-Down: ${fDept} by Job Level`
    : "Average Base Salary by Department";
  document.getElementById("drillHint").textContent = isDrill
    ? "Showing Job Levels (click Reset or select All Departments)"
    : "Click a bar to drill into Job Levels";

  const groupField = isDrill ? "job_level" : "department_name";
  const groups = {};
  filtered.forEach(r => { (groups[r[groupField]] ||= []).push(r.base_salary); });
  const barItems = Object.entries(groups)
    .map(([k, arr]) => ({ label: k, avg: arr.reduce((a, b) => a + b, 0) / arr.length, count: arr.length }))
    .sort((a, b) => b.avg - a.avg);
  const maxAvg = Math.max(...barItems.map(b => b.avg), 1);

  const deptBarsEl = document.getElementById("deptBars");
  deptBarsEl.innerHTML = barItems.map(b => `
    <div class="bar-row" data-key="${escHtml(b.label)}">
      <div class="bar-label" title="${escHtml(b.label)} (${b.count})">${escHtml(b.label)} (${b.count})</div>
      <div class="bar-track"><div class="bar-fill" style="width:${(b.avg / maxAvg * 100).toFixed(1)}%"></div></div>
      <div class="bar-val">${fmtMoney(b.avg)}</div>
    </div>
  `).join("");

  if (!isDrill) {
    deptBarsEl.querySelectorAll(".bar-row").forEach(el => {
      el.addEventListener("click", () => {
        document.getElementById("fDept").value = el.dataset.key;
        render();
      });
    });
  }

  // Salary band stacked bars
  document.getElementById("bandLegend").innerHTML = BAND_ORDER.map(b =>
    `<span class="legend-item"><span class="dot" style="background:${BAND_COLORS[b]}"></span>${b}</span>`
  ).join("");

  const bandGroups = {};
  filtered.forEach(r => {
    (bandGroups[r.department_name] ||= {});
    bandGroups[r.department_name][r.salary_band_label] = (bandGroups[r.department_name][r.salary_band_label] || 0) + 1;
  });
  const bandDepts = Object.keys(bandGroups).sort();
  document.getElementById("bandBars").innerHTML = bandDepts.map(dept => {
    const counts = bandGroups[dept];
    const total = Object.values(counts).reduce((a, b) => a + b, 0);
    const segs = BAND_ORDER.map(b => {
      const c = counts[b] || 0;
      const pct = total ? (c / total * 100) : 0;
      return c ? `<div title="${escHtml(dept)} | ${escHtml(b)}: ${c} (${pct.toFixed(1)}%)" style="width:${pct.toFixed(2)}%;background:${BAND_COLORS[b]}"></div>` : "";
    }).join("");
    return `<div class="stacked-row"><div class="bar-label">${escHtml(dept)}</div><div class="stacked-track">${segs}</div><div class="bar-val">${total}</div></div>`;
  }).join("");

  // Monthly hiring trend SVG
  const byMonth = {};
  filtered.forEach(r => { byMonth[r.hire_year_month] = (byMonth[r.hire_year_month] || 0) + 1; });
  const months = Object.keys(byMonth).sort();
  const svg = document.getElementById("trendSvg");
  if (!months.length) {
    svg.innerHTML = `<text x="320" y="115" fill="#94a3b8" text-anchor="middle">No data for current filter</text>`;
  } else {
    let cum = 0;
    const pts = months.map(m => { cum += byMonth[m]; return { m, hires: byMonth[m], cum }; });
    const maxH = Math.max(...pts.map(p => p.hires), 1);
    const maxC = Math.max(...pts.map(p => p.cum), 1);
    const padL = 36, padR = 40, padT = 18, padB = 34;
    const w = 640 - padL - padR, h = 230 - padT - padB;
    const step = w / pts.length;
    const barW = Math.max(4, step * 0.65);

    const bars = pts.map((p, i) => {
      const bh = (p.hires / maxH) * h;
      const x = padL + i * step + (step - barW) / 2;
      const y = padT + h - bh;
      return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${bh.toFixed(1)}" rx="2" fill="#38bdf8" opacity="0.75"><title>${p.m}: ${p.hires} hires (Cumulative: ${p.cum})</title></rect>`;
    }).join("");

    const linePts = pts.map((p, i) => {
      const x = padL + i * step + step / 2;
      const y = padT + h - (p.cum / maxC) * h;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");

    const labels = pts.filter((_, i) => i === 0 || i === pts.length - 1 || i % Math.ceil(pts.length / 6) === 0).map(p => {
      const i = pts.indexOf(p);
      const x = padL + i * step + step / 2;
      return `<text x="${x.toFixed(1)}" y="216" fill="#94a3b8" font-size="10" text-anchor="middle">${p.m}</text>`;
    }).join("");

    svg.innerHTML = `
      <line x1="${padL}" y1="${padT + h}" x2="${640 - padR}" y2="${padT + h}" stroke="#334155"/>
      ${bars}
      <polyline fill="none" stroke="#fbbf24" stroke-width="2.2" points="${linePts}"/>
      ${labels}
      <text x="6" y="${padT + 8}" fill="#38bdf8" font-size="10">${maxH}</text>
      <text x="${640 - padR + 6}" y="${padT + 8}" fill="#fbbf24" font-size="10">${maxC}</text>
    `;
  }

  // Ranking table (all matching rows; no silent 60-row truncation)
  ranked.sort((a, b) => a.department_name.localeCompare(b.department_name) || a.rank - b.rank || a.employee_id.localeCompare(b.employee_id));
  document.getElementById("rankTbody").innerHTML = ranked.map(r => {
    const diff = r.rank !== r.dense_rank;
    return `<tr class="${diff ? "tie-diff" : ""}">
      <td><strong>${escHtml(r.employee_id)}</strong> ${escHtml(r.full_name)}</td>
      <td>${escHtml(r.department_name)}</td>
      <td class="num">${fmtMoney(r.base_salary)}</td>
      <td class="num">${r.rank}</td>
      <td class="num">${r.dense_rank} ${diff ? '<span class="pill pill-tie">tie gap</span>' : ""}</td>
    </tr>`;
  }).join("");
}

["fDept", "fLevel", "fType", "fYear"].forEach(id => document.getElementById(id).addEventListener("change", render));
document.getElementById("btnReset").addEventListener("click", () => {
  ["fDept", "fLevel", "fType", "fYear"].forEach(id => document.getElementById(id).value = "ALL");
  render();
});
render();
</script>
</body>
</html>
"""


def build_preview_html(
    clean_csv: Path,
    quarantine_csv: Path | None,
    summary_json: Path | None,
    out_path: Path,
) -> Path:
    """Build standalone interactive HTML dashboard preview from cleaned CSV data."""
    rows = load_csv_rows(clean_csv, required_columns=_PREVIEW_COLUMNS)

    quarantined_count = 0
    if quarantine_csv is not None and quarantine_csv.exists():
        quarantined_count = len(load_csv_rows(quarantine_csv))

    as_of_date = "2026-12-15"
    if summary_json is not None and summary_json.exists():
        summary = json.loads(summary_json.read_text(encoding="utf-8"))
        if not isinstance(summary, dict):
            raise SchemaValidationError("cleaning summary must be a JSON object")
        raw_as_of_date = summary.get("as_of_date", as_of_date)
        if not isinstance(raw_as_of_date, str):
            raise ValueError("cleaning summary as_of_date must be an ISO date string")
        try:
            as_of_date = date.fromisoformat(raw_as_of_date).isoformat()
        except ValueError as exc:
            raise ValueError("cleaning summary as_of_date must be a valid ISO date") from exc

    slim = [
        {
            "employee_id": r["employee_id"],
            "full_name": r["full_name"],
            "department_name": r["department_name"],
            "job_level": r["job_level"],
            "employment_type": r["employment_type"],
            "hire_date": r["hire_date"],
            "hire_year_month": r["hire_year_month"],
            "base_salary": int(r["base_salary"]),
            "total_compensation": int(r["total_compensation"]),
            "salary_band_label": r["salary_band_label"],
        }
        for r in rows
    ]
    safe_json = json.dumps(slim).replace("</", "<\\/")
    rendered = (
        HTML_TEMPLATE
        .replace("__DATA_JSON__", safe_json)
        .replace("__AS_OF_DATE__", as_of_date)
        .replace("16 DQ rows quarantined", f"{quarantined_count} DQ rows quarantined")
        .replace("200 Active Records", f"{len(slim)} Active Records")
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(rendered, encoding="utf-8")
    return out_path


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    out_path = build_preview_html(
        clean_csv=project_root / "data" / "processed" / "hr_salaries_clean.csv",
        quarantine_csv=project_root / "data" / "processed" / "data_quality_quarantine.csv",
        summary_json=project_root / "data" / "processed" / "cleaning_summary.json",
        out_path=project_root / "powerbi" / "dashboard_preview.html",
    )
    print(f"Generated interactive HTML preview at {out_path}")


if __name__ == "__main__":
    main()
