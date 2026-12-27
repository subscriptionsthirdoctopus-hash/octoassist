"""Server-rendered inline-SVG chart helpers.

Tiny by design — these are illustrations of summary data, not interactive
visualisations. Output is a string of SVG markup safe to drop into a
Jinja template (with the `safe` filter).
"""
from __future__ import annotations

import math
from html import escape


# ----------  Brand palette (dark-mode tuned) ----------
# These are used for SVG fills/strokes inside server-rendered charts. The
# constants are dark-mode safe — labels/axis ticks read on a dark surface,
# data colours stay vivid. (Light-on-light or dark-on-dark would be invisible.)

NAVY  = "#cbd5e1"   # slate-300 — used for chart text labels (renamed-in-spirit)
TEAL  = "#3b82f6"   # accent blue — primary data colour
SLATE = "#94a3b8"   # slate-400 — axis ticks, captions, "(N%)" suffixes
LINE  = "#2e3a55"   # subtle dark border — grid lines on plots
GREEN = "#22c55e"
AMBER = "#f59e0b"
RED   = "#ef4444"
BLUE  = "#3b82f6"
PURPLE = "#a78bfa"

# Status colour mapping — dark-mode tuned to match the .status pill palette
# in styles.css. Bright, saturated chips that sing on the dark surface.
STATUS_COLORS = {
    "open":          "#3b82f6",
    "in_progress":   "#f59e0b",
    "on_hold":       "#a78bfa",
    "resolved":      "#22c55e",
    "closed":        "#94a3b8",
    "cancelled":     "#ef4444",
    # change/problem extras
    "draft":         "#94a3b8",
    "under_review":  "#f59e0b",
    "approved":      "#22c55e",
    "rejected":      "#ef4444",
    "completed":     "#22c55e",
    "failed":        "#ef4444",
    "investigating": "#f59e0b",
    "root_cause_identified": "#a78bfa",
    "workaround_in_place":   "#a78bfa",
}

PRIORITY_COLORS = {
    "low":      "#94a3b8",
    "medium":   "#3b82f6",
    "high":     "#f59e0b",
    "critical": "#ef4444",
}

DEFAULT_PALETTE = [TEAL, NAVY, AMBER, GREEN, PURPLE, RED, BLUE, "#7c5cff", "#3aa6f0"]


# ----------  Helpers ----------

def _fmt(n: float) -> str:
    return f"{n:.1f}".rstrip("0").rstrip(".") if isinstance(n, float) else str(n)


def _color_for(label: str, palette_idx: int = 0) -> str:
    if label in STATUS_COLORS:
        return STATUS_COLORS[label]
    if label in PRIORITY_COLORS:
        return PRIORITY_COLORS[label]
    return DEFAULT_PALETTE[palette_idx % len(DEFAULT_PALETTE)]


# ----------  Donut chart ----------

def donut(
    data: list[tuple[str, int]],
    *,
    size: int = 180,
    thickness: int = 22,
    show_legend: bool = True,
) -> str:
    """Render a donut chart from `data = [(label, count), ...]`.

    Returns the wrapping HTML — the donut SVG plus a flex legend below it.
    """
    total = sum(c for _, c in data)
    if total <= 0:
        return f'<div class="chart-empty" style="height:{size}px;display:flex;align-items:center;justify-content:center;color:{SLATE};font-size:13px;">No data</div>'

    cx = cy = size / 2
    radius = (size - thickness) / 2
    circumference = 2 * math.pi * radius

    segments = []
    cumulative = 0.0
    legend_items = []
    for idx, (label, count) in enumerate(data):
        if count <= 0:
            continue
        color = _color_for(label, idx)
        length = (count / total) * circumference
        offset = -cumulative
        segments.append(
            f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" '
            f'stroke="{color}" stroke-width="{thickness}" '
            f'stroke-dasharray="{length:.2f} {circumference - length:.2f}" '
            f'stroke-dashoffset="{offset:.2f}" '
            f'transform="rotate(-90 {cx} {cy})" '
            f'><title>{escape(label)}: {count}</title></circle>'
        )
        cumulative += length
        pct = round(100 * count / total)
        legend_items.append(
            f'<li><span class="dot" style="background:{color}"></span>'
            f'<span class="lbl">{escape(label.replace("_", " "))}</span>'
            f'<span class="val">{count} <span style="color:{SLATE}">({pct}%)</span></span></li>'
        )

    # Theme-adaptive via currentColor — total uses the parent text colour at
    # full weight, the 'TOTAL' caption uses fill-opacity to dim it without
    # picking a hardcoded slate that breaks in the opposite theme.
    centre_text = (
        f'<text x="{cx}" y="{cy - 4}" text-anchor="middle" font-size="22" font-weight="700" fill="currentColor">{total}</text>'
        f'<text x="{cx}" y="{cy + 14}" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity="0.6" letter-spacing="1">TOTAL</text>'
    )

    legend = (
        f'<ul class="chart-legend">{"".join(legend_items)}</ul>'
        if show_legend else ""
    )

    return (
        f'<div class="chart-donut">'
        f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}">'
        f'{"".join(segments)}{centre_text}'
        f'</svg>{legend}</div>'
    )


# ----------  Horizontal bar chart ----------

def bars_h(
    data: list[tuple[str, int]],
    *,
    width: int = 480,
    bar_height: int = 22,
    label_w: int = 160,
    show_value: bool = True,
) -> str:
    """Horizontal bar chart — theme-adaptive.

    Layout: [label column] · [track + filled bar] · [count badge inline at bar end].

    - Labels are right-truncated with an ellipsis when they exceed label_w
      (rough 6.5px-per-char heuristic for the 12px sans font). Full text
      is exposed via a hover <title>.
    - Every bar sits in a subtle track so the eye can follow each row from
      label → bar → count even when the bar itself is short.
    - The count badge is inline — placed right after the bar's filled width
      with a minimum left-offset so it never overlaps the label or the
      track edge.
    - Text fill is `currentColor` so it inherits from the parent CSS color
      — auto-adapts to light + dark themes without needing rebuilds.
    """
    if not data:
        return ('<div class="chart-empty" style="color:var(--text-3);'
                'font-size:13px;padding:24px;">No data</div>')
    max_val = max((c for _, c in data), default=0) or 1
    row_pitch = bar_height + 8
    height = len(data) * row_pitch + 4
    VALUE_COL_W = 44                                # right-edge buffer
    bar_x = label_w + 12                            # gap between label and bar
    bar_max = max(60, width - label_w - VALUE_COL_W - 24)
    MIN_VALUE_OFFSET = 60                           # short bars never push value too close to label

    def _truncate(text: str) -> str:
        max_chars = max(8, int(label_w / 6.5))
        s = str(text or "")
        return s if len(s) <= max_chars else s[: max_chars - 1].rstrip() + "…"

    rows: list[str] = []
    for i, (label, count) in enumerate(data):
        y = i * row_pitch
        bar_w = (count / max_val) * bar_max
        bar_w_clamped = max(bar_w, 3.0)             # ≥3px even for count=0
        color = _color_for(label, i)
        truncated = _truncate(label)
        text_y = y + bar_height / 2 + 4
        # Inline value position: right after the bar end, but never closer
        # than MIN_VALUE_OFFSET from bar_x (so short bars don't dump the
        # count badge on top of the label).
        value_x = bar_x + max(bar_w_clamped + 8, MIN_VALUE_OFFSET)

        rows.append(
            # Label (truncated + tooltip-safe full text)
            f'<text x="0" y="{text_y}" font-size="12.5" font-weight="500" fill="currentColor">'
            f'<title>{escape(str(label))}</title>{escape(truncated)}</text>'
            # Subtle track behind the bar — gives every row a visible spine
            f'<rect x="{bar_x}" y="{y + 4}" width="{bar_max:.1f}" height="{bar_height - 8}" rx="3" '
            f'fill="currentColor" fill-opacity="0.08"/>'
            # The actual data bar
            f'<rect x="{bar_x}" y="{y + 4}" width="{bar_w_clamped:.1f}" height="{bar_height - 8}" '
            f'rx="3" fill="{color}"/>'
        )
        if show_value:
            rows.append(
                f'<text x="{value_x:.1f}" y="{text_y}" font-size="12.5" '
                f'fill="currentColor" font-weight="700">{count}</text>'
            )
    return (f'<svg class="chart-bars" viewBox="0 0 {width} {height}" '
            f'width="100%" preserveAspectRatio="xMinYMin meet">'
            f'{"".join(rows)}</svg>')


# ----------  Grouped horizontal bars ----------

def bars_grouped_h(
    data: list[tuple[str, list[int]]],
    series: list[str],
    *,
    width: int = 560,
    label_w: int = 200,
    bar_height: int = 11,
    gap: int = 3,
    colors: list[str] | None = None,
) -> str:
    """Horizontal grouped bars — one group per label, one bar per series.

    `data = [(label, [v_series0, v_series1, ...]), ...]`, `series` names the
    bars in order. Same layout conventions as bars_h (label column, tracks,
    inline value, currentColor text) plus a legend row on top.
    """
    if not data or not series:
        return ('<div class="chart-empty" style="color:var(--text-3);'
                'font-size:13px;padding:24px;">No data</div>')
    colors = colors or [TEAL, GREEN, AMBER, PURPLE, RED]
    n = len(series)
    group_h = n * bar_height + (n - 1) * gap
    row_pitch = group_h + 14
    legend_h = 24
    height = len(data) * row_pitch + legend_h + 4
    max_val = max((v for _, vals in data for v in vals), default=0) or 1
    VALUE_COL_W = 44
    bar_x = label_w + 12
    bar_max = max(60, width - label_w - VALUE_COL_W - 24)

    def _truncate(text: str) -> str:
        max_chars = max(8, int(label_w / 6.5))
        t = str(text or "")
        return t if len(t) <= max_chars else t[: max_chars - 1].rstrip() + "…"

    out: list[str] = []
    lx = 0
    for j, name in enumerate(series):
        out.append(
            f'<rect x="{lx}" y="4" width="10" height="10" rx="2" fill="{colors[j % len(colors)]}"/>'
            f'<text x="{lx + 14}" y="13" font-size="11.5" fill="currentColor" fill-opacity="0.8">{escape(name)}</text>'
        )
        lx += 14 + int(len(name) * 6.5) + 18

    for i, (label, vals) in enumerate(data):
        y0 = legend_h + i * row_pitch
        out.append(
            f'<text x="0" y="{y0 + group_h / 2 + 4:.1f}" font-size="12.5" font-weight="500" fill="currentColor">'
            f'<title>{escape(str(label))}</title>{escape(_truncate(label))}</text>'
        )
        for j in range(n):
            v = int(vals[j]) if j < len(vals) else 0
            y = y0 + j * (bar_height + gap)
            w = max((v / max_val) * bar_max, 3.0)
            out.append(
                f'<rect x="{bar_x}" y="{y}" width="{bar_max:.1f}" height="{bar_height}" rx="2" '
                f'fill="currentColor" fill-opacity="0.08"/>'
                f'<rect x="{bar_x}" y="{y}" width="{w:.1f}" height="{bar_height}" rx="2" '
                f'fill="{colors[j % len(colors)]}"><title>{escape(str(label))} — {escape(series[j])}: {v}</title></rect>'
                f'<text x="{bar_x + w + 6:.1f}" y="{y + bar_height - 2}" font-size="10.5" '
                f'fill="currentColor" font-weight="700">{v}</text>'
            )
    return (f'<svg class="chart-bars" viewBox="0 0 {width} {height}" '
            f'width="100%" preserveAspectRatio="xMinYMin meet">{"".join(out)}</svg>')


# ----------  Multi-series line ----------

def line_multi(
    labels: list[str],
    series: list[tuple[str, list[float]]],
    *,
    width: int = 720,
    height: int = 220,
    colors: list[str] | None = None,
) -> str:
    """Several lines on one plot. `labels` are the shared x categories,
    `series = [(name, [v per label]), ...]`. Legend top-right."""
    if not labels or not series:
        return f'<div class="chart-empty" style="color:{SLATE};font-size:13px;padding:24px;">No data</div>'
    colors = colors or [TEAL, GREEN, AMBER, PURPLE, RED]
    pad_l, pad_r, pad_t, pad_b = 38, 8, 26, 28
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    n = len(labels)
    max_v = max((v for _, vals in series for v in vals), default=0) or 1

    parts: list[str] = []
    for frac in (0, 0.25, 0.5, 0.75, 1.0):
        y = pad_t + (1 - frac) * plot_h
        parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + plot_w}" y2="{y:.1f}" '
            f'stroke="currentColor" stroke-opacity="0.12" stroke-width="1"/>'
            f'<text x="{pad_l - 4}" y="{y + 3:.1f}" font-size="10" fill="currentColor" '
            f'fill-opacity="0.6" text-anchor="end">{int(round(max_v * frac))}</text>'
        )

    def _x(i: int) -> float:
        return pad_l + (i / max(1, n - 1)) * plot_w

    for j, (name, vals) in enumerate(series):
        color = colors[j % len(colors)]
        pts = [(_x(i), pad_t + (1 - (float(vals[i]) / max_v)) * plot_h, labels[i], vals[i])
               for i in range(min(n, len(vals)))]
        if not pts:
            continue
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in pts)
        parts.append(
            f'<polyline points="{poly}" fill="none" stroke="{color}" stroke-width="2" '
            f'stroke-linejoin="round" stroke-linecap="round"/>'
        )
        parts.extend(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}"><title>{escape(str(lbl))} — {escape(name)}: {int(v)}</title></circle>'
            for x, y, lbl, v in pts
        )

    # legend, top-right
    lx = width - pad_r
    for j in reversed(range(len(series))):
        name = series[j][0]
        tw = int(len(name) * 6.5)
        lx -= tw + 16
        parts.append(
            f'<rect x="{lx}" y="4" width="10" height="10" rx="2" fill="{colors[j % len(colors)]}"/>'
            f'<text x="{lx + 14}" y="13" font-size="11.5" fill="currentColor" fill-opacity="0.8">{escape(name)}</text>'
        )
        lx -= 12

    step = max(1, (n + 7) // 8)
    for i in range(0, n, step):
        parts.append(
            f'<text x="{_x(i):.1f}" y="{pad_t + plot_h + 16}" font-size="10" fill="currentColor" '
            f'fill-opacity="0.6" text-anchor="middle">{escape(str(labels[i]))}</text>'
        )
    if (n - 1) % step:
        parts.append(
            f'<text x="{_x(n - 1):.1f}" y="{pad_t + plot_h + 16}" font-size="10" fill="currentColor" '
            f'fill-opacity="0.6" text-anchor="middle">{escape(str(labels[-1]))}</text>'
        )

    return (f'<svg class="chart-line" viewBox="0 0 {width} {height}" width="100%" '
            f'preserveAspectRatio="xMinYMin meet">{"".join(parts)}</svg>')


# ----------  Time-series line ----------

def line_series(
    points: list[tuple[str, float]],
    *,
    width: int = 720,
    height: int = 200,
    y_label: str = "",
) -> str:
    if not points:
        return f'<div class="chart-empty" style="color:{SLATE};font-size:13px;padding:24px;">No data</div>'
    pad_l, pad_r, pad_t, pad_b = 38, 8, 12, 28
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    values = [v for _, v in points]
    max_v = max(values) or 1

    # Y-axis grid lines + tick labels — currentColor at low opacity for grid
    # so it reads as a subtle separator in both themes; axis numerals slightly
    # stronger so they're legible.
    grid = []
    for frac in (0, 0.25, 0.5, 0.75, 1.0):
        y = pad_t + (1 - frac) * plot_h
        v = max_v * frac
        grid.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + plot_w}" y2="{y:.1f}" '
            f'stroke="currentColor" stroke-opacity="0.12" stroke-width="1"/>'
            f'<text x="{pad_l - 4}" y="{y + 3:.1f}" font-size="10" fill="currentColor" '
            f'fill-opacity="0.6" text-anchor="end">{int(round(v))}</text>'
        )

    n = len(points)
    pts = []
    for i, (lbl, v) in enumerate(points):
        x = pad_l + (i / max(1, n - 1)) * plot_w
        y = pad_t + (1 - (v / max_v if max_v else 0)) * plot_h
        pts.append((x, y, lbl, v))

    polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in pts)
    fill_path = (
        f"M {pts[0][0]:.1f} {pad_t + plot_h} "
        + " ".join(f"L {x:.1f} {y:.1f}" for x, y, _, _ in pts)
        + f" L {pts[-1][0]:.1f} {pad_t + plot_h} Z"
    )

    # X-axis labels (sparse — first, mid, last + every 7th)
    x_labels = []
    show_idxs = {0, n // 4, n // 2, (3 * n) // 4, n - 1}
    for idx in sorted(show_idxs):
        if idx >= n:
            continue
        x, _, lbl, _ = pts[idx]
        x_labels.append(
            f'<text x="{x:.1f}" y="{pad_t + plot_h + 16}" font-size="10" '
            f'fill="currentColor" fill-opacity="0.6" text-anchor="middle">{escape(lbl)}</text>'
        )

    dots = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.5" fill="{TEAL}"><title>{escape(lbl)}: {int(v)}</title></circle>'
        for x, y, lbl, v in pts
    )

    return (
        f'<svg class="chart-line" viewBox="0 0 {width} {height}" width="100%" preserveAspectRatio="xMinYMin meet">'
        f'{"".join(grid)}'
        f'<path d="{fill_path}" fill="{TEAL}" fill-opacity="0.12"/>'
        f'<polyline points="{polyline}" fill="none" stroke="{TEAL}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
        f'{dots}'
        f'{"".join(x_labels)}'
        f'</svg>'
    )
