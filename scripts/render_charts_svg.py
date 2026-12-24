"""Zero-dependency pure-Python SVG chart generator for reports/kpis.json.

Allows Linux/macOS/CI environments without matplotlib to render clean,
accessible, titled vector charts for all four core dashboard views.
"""

from __future__ import annotations

import html
import math
from pathlib import Path
from typing import Any

from io_utils import load_json

_BG = "#f8fafc"
_TEXT = "#0f172a"
_MUTED = "#475569"
_GRID = "#e2e8f0"
_BLUE = "#2563eb"
_NAVY = "#1e3a8a"
_TEAL = "#0d9488"
_AMBER = "#d97706"
_ROSE = "#e11d48"
_PURPLE = "#7c3aed"
_SKY = "#0284c7"


def _nice_ceiling(value: float, step: int) -> int:
    if value <= 0:
        return step
    return int(math.ceil(value / step) * step)


def _svg_header(width: int, height: int, title: str, subtitle: str) -> list[str]:
    t = html.escape(title)
    s = html.escape(subtitle)
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{t}">',
        f'<rect width="{width}" height="{height}" fill="{_BG}"/>',
        f'<text x="70" y="38" font-family="Segoe UI, Arial, sans-serif" font-size="20" font-weight="700" fill="{_TEXT}">{t}</text>',
        f'<text x="70" y="62" font-family="Segoe UI, Arial, sans-serif" font-size="13" fill="{_MUTED}">{s}</text>',
    ]


def _render_monthly_hiring_svg(data: dict[str, Any], out_path: Path) -> None:
    w, h = 1100, 560
    left, top, right, bottom = 85, 95, 1040, 480
    pw, ph = right - left, bottom - top
    months = data["monthly_hiring_trends"]
    max_y = _nice_ceiling(max((m["monthly_hires"] for m in months), default=1), 2)
    as_of = data["data_quality"]["as_of_date"]

    parts = _svg_header(
        w, h,
        "Monthly Hiring Trend",
        f"Validated hires per calendar month (future offers excluded as of {as_of})",
    )
    for yv in range(0, max_y + 1, 2):
        yp = bottom - (yv / max_y) * ph
        parts.append(f'<line x1="{left}" y1="{yp:.1f}" x2="{right}" y2="{yp:.1f}" stroke="{_GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{left - 12}" y="{yp + 4:.1f}" text-anchor="end" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="{_MUTED}">{yv}</text>')

    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" stroke="{_MUTED}" stroke-width="1.5"/>')
    parts.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="{_MUTED}" stroke-width="1.5"/>')

    step = pw / max(len(months), 1)
    bar_w = max(6.0, step * 0.64)
    line_pts: list[str] = []
    label_stride = max(1, len(months) // 8)
    for idx, m in enumerate(months):
        bh = (m["monthly_hires"] / max_y) * ph
        x = left + idx * step + (step - bar_w) / 2
        y = bottom - bh
        title = html.escape(f"{m['hire_month']}: {m['monthly_hires']} hires (cumulative {m['cumulative_hires']})")
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="2" fill="{_BLUE}" opacity="0.88"><title>{title}</title></rect>')
        cx = x + bar_w / 2
        line_pts.append(f"{cx:.1f},{y:.1f}")
        if idx == 0 or idx == len(months) - 1 or idx % label_stride == 0:
            parts.append(f'<text x="{cx:.1f}" y="{bottom + 20}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="{_MUTED}">{html.escape(m["hire_month"])}</text>')

    if len(line_pts) > 1:
        parts.append(f'<polyline fill="none" stroke="{_AMBER}" stroke-width="2.5" points="{" ".join(line_pts)}"/>')

    parts.append(f'<text x="{w / 2:.0f}" y="{h - 18}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" fill="{_TEXT}">Hire Month (YYYY-MM)</text>')
    parts.append(f'<text x="26" y="{(top + bottom) / 2:.0f}" text-anchor="middle" transform="rotate(-90 26 {(top + bottom) / 2:.0f})" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" fill="{_TEXT}">Monthly Hires (Count)</text>')
    parts.append("</svg>\n")
    out_path.write_text("\n".join(parts), encoding="utf-8")


def _render_dept_salary_svg(data: dict[str, Any], out_path: Path) -> None:
    w, h = 1100, 560
    left, top, right, bottom = 250, 95, 1020, 480
    pw, ph = right - left, bottom - top
    depts = data["department_comparison"]
    org_avg = data["overall_kpis"]["overall_avg_base_salary"]
    max_x = _nice_ceiling(max((d["sql_avg_salary"] for d in depts), default=1000) * 1.15, 20000)

    parts = _svg_header(
        w, h,
        "Average Base Salary by Department (Ranked)",
        f"SQL AVG(base_salary) verified vs manual calculation | Org Avg = ${org_avg:,.2f}",
    )
    for xv in range(0, max_x + 1, 20000):
        xp = left + (xv / max_x) * pw
        parts.append(f'<line x1="{xp:.1f}" y1="{top}" x2="{xp:.1f}" y2="{bottom}" stroke="{_GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{xp:.1f}" y="{bottom + 20}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="{_MUTED}">${xv // 1000}k</text>')

    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" stroke="{_MUTED}" stroke-width="1.5"/>')
    parts.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="{_MUTED}" stroke-width="1.5"/>')

    colors = [_NAVY, _BLUE, _TEAL, _SKY, _AMBER, "#b45309"]
    row_step = ph / max(len(depts), 1)
    row_h = row_step * 0.56
    for idx, d in enumerate(depts):
        bw = (d["sql_avg_salary"] / max_x) * pw
        y = top + idx * row_step + (row_step - row_h) / 2
        label = html.escape(f"#{d['dept_rank']} {d['department_name']}")
        val_txt = html.escape(f"${d['sql_avg_salary']:,.2f} (n={d['headcount']})")
        parts.append(f'<rect x="{left}" y="{y:.1f}" width="{bw:.1f}" height="{row_h:.1f}" rx="4" fill="{colors[idx % len(colors)]}"/>')
        parts.append(f'<text x="{left - 12}" y="{y + row_h / 2 + 5:.1f}" text-anchor="end" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="600" fill="{_TEXT}">{label}</text>')
        parts.append(f'<text x="{left + bw + 8:.1f}" y="{y + row_h / 2 + 5:.1f}" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="600" fill="{_TEXT}">{val_txt}</text>')

    org_x = left + (org_avg / max_x) * pw
    parts.append(f'<line x1="{org_x:.1f}" y1="{top}" x2="{org_x:.1f}" y2="{bottom}" stroke="{_ROSE}" stroke-width="2" stroke-dasharray="6,4"/>')
    parts.append(f'<text x="{org_x + 6:.1f}" y="{top + 14}" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" font-weight="700" fill="{_ROSE}">Org Avg ${org_avg:,.0f}</text>')

    parts.append(f'<text x="{(left + right) / 2:.0f}" y="{h - 18}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" fill="{_TEXT}">Average Base Salary (USD)</text>')
    parts.append("</svg>\n")
    out_path.write_text("\n".join(parts), encoding="utf-8")


def _render_salary_bands_svg(data: dict[str, Any], out_path: Path) -> None:
    w, h = 1100, 560
    left, top, right, bottom = 85, 95, 1040, 475
    pw, ph = right - left, bottom - top
    bands = data["salary_band_distribution"]
    total_hc = max(data["overall_kpis"]["active_headcount"], 1)
    max_y = _nice_ceiling(max((b["headcount"] for b in bands), default=1) * 1.15, 20)

    parts = _svg_header(
        w, h,
        "Workforce Distribution by Salary Band",
        f"Distribution across {len(bands)} standardized compensation bands (n={total_hc})",
    )
    step_y = max(10, max_y // 5)
    for yv in range(0, max_y + 1, step_y):
        yp = bottom - (yv / max_y) * ph
        parts.append(f'<line x1="{left}" y1="{yp:.1f}" x2="{right}" y2="{yp:.1f}" stroke="{_GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{left - 12}" y="{yp + 4:.1f}" text-anchor="end" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="{_MUTED}">{yv}</text>')

    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" stroke="{_MUTED}" stroke-width="1.5"/>')
    parts.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="{_MUTED}" stroke-width="1.5"/>')

    colors = ["#38bdf8", _BLUE, _TEAL, "#f59e0b", _ROSE]
    step = pw / max(len(bands), 1)
    bar_w = step * 0.54
    for idx, b in enumerate(bands):
        bh = (b["headcount"] / max_y) * ph
        x = left + idx * step + (step - bar_w) / 2
        y = bottom - bh
        pct = 100.0 * b["headcount"] / total_hc
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="{colors[idx % len(colors)]}"/>')
        parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{y - 8:.1f}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="700" fill="{_TEXT}">{b["headcount"]} ({pct:.1f}%)</text>')
        parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{bottom + 22}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="{_MUTED}">{html.escape(b["salary_band_label"])}</text>')

    parts.append(f'<text x="{(left + right) / 2:.0f}" y="{h - 18}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" fill="{_TEXT}">Standardized Salary Band</text>')
    parts.append(f'<text x="26" y="{(top + bottom) / 2:.0f}" text-anchor="middle" transform="rotate(-90 26 {(top + bottom) / 2:.0f})" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" fill="{_TEXT}">Employee Headcount</text>')
    parts.append("</svg>\n")
    out_path.write_text("\n".join(parts), encoding="utf-8")


def _render_dq_and_ties_svg(data: dict[str, Any], out_path: Path) -> None:
    w, h = 1100, 560
    left, top, right, bottom = 310, 95, 1020, 480
    pw, ph = right - left, bottom - top
    dq = data["data_quality"]
    ov = data["overall_kpis"]
    items = [
        ("Dept Casing/Whitespace Fixed", int(dq["department_casing_standardized"]), _SKY),
        ("Salary Tie Groups (RANK != DENSE)", int(ov["salary_tie_group_count"]), _NAVY),
        (f"Future Hire Dates (>{dq['as_of_date']})", int(dq["future_hires_quarantined"]), _ROSE),
        ("Exact Duplicate Employee IDs", int(dq["exact_duplicates_removed"]), _AMBER),
        ("Conflicting Duplicate Emp IDs", int(dq["conflicting_duplicates_superseded"]), _PURPLE),
        ("Missing Education Imputed", int(dq["missing_education_filled"]), _TEAL),
    ]
    max_x = _nice_ceiling(max((it[1] for it in items), default=1) * 1.2, 10)

    parts = _svg_header(
        w, h,
        "Problem Area Audit: Data-Quality Fixes & Salary Tie Groups",
        f"{dq['quarantined_row_count']} quarantined rows | {ov['salary_tie_group_count']} tie groups ({ov['rank_vs_dense_rank_divergent_rows']} divergent rows)",
    )
    step_x = max(5, max_x // 4)
    for xv in range(0, max_x + 1, step_x):
        xp = left + (xv / max_x) * pw
        parts.append(f'<line x1="{xp:.1f}" y1="{top}" x2="{xp:.1f}" y2="{bottom}" stroke="{_GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{xp:.1f}" y="{bottom + 20}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="{_MUTED}">{xv}</text>')

    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" stroke="{_MUTED}" stroke-width="1.5"/>')
    parts.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="{_MUTED}" stroke-width="1.5"/>')

    row_step = ph / len(items)
    row_h = row_step * 0.56
    for idx, (label, val, color) in enumerate(items):
        bw = (val / max_x) * pw
        y = top + idx * row_step + (row_step - row_h) / 2
        parts.append(f'<rect x="{left}" y="{y:.1f}" width="{bw:.1f}" height="{row_h:.1f}" rx="4" fill="{color}"/>')
        parts.append(f'<text x="{left - 12}" y="{y + row_h / 2 + 5:.1f}" text-anchor="end" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="600" fill="{_TEXT}">{html.escape(label)}</text>')
        parts.append(f'<text x="{left + bw + 8:.1f}" y="{y + row_h / 2 + 5:.1f}" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="700" fill="{_TEXT}">{val}</text>')

    parts.append(f'<text x="{(left + right) / 2:.0f}" y="{h - 18}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" fill="{_TEXT}">Rows / Groups Affected (Count)</text>')
    parts.append("</svg>\n")
    out_path.write_text("\n".join(parts), encoding="utf-8")


def render_charts_svg(kpis_path: Path, charts_dir: Path) -> list[Path]:
    """Render all 4 analytical SVG charts from reports/kpis.json."""
    data = load_json(kpis_path)
    charts_dir.mkdir(parents=True, exist_ok=True)
    outputs = [
        charts_dir / "01_monthly_hiring_trend.svg",
        charts_dir / "02_avg_salary_by_department.svg",
        charts_dir / "03_salary_band_distribution.svg",
        charts_dir / "04_problem_area_dq_and_ties.svg",
    ]
    _render_monthly_hiring_svg(data, outputs[0])
    _render_dept_salary_svg(data, outputs[1])
    _render_salary_bands_svg(data, outputs[2])
    _render_dq_and_ties_svg(data, outputs[3])
    return outputs
