"""
Charting – clean, overlap-free Matplotlib figures for TaxMate AI.

make_receipt_chart(line_categories, vendor_category, total, label_type='Item')
    → Single/batch receipt breakdown:
      - Donut chart + dedicated non-overlapping legend table + horizontal bar chart

make_history_chart(agg)
    → 5-panel history dashboard:
      [0] Monthly spending trend – combined bar + cumulative line
      [1] Spending by Category – donut + clean legend table
      [2] Cumulative spending line
      [3] Product Breakdown – horizontal bar
      [4] Top Vendors – horizontal bar with amount + % share
"""

import os
import tempfile
import uuid
from datetime import datetime

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import numpy as np
from matplotlib.lines import Line2D

# ── Shared palette / style (warm editorial light theme) ──────────────────────
BG_DARK  = '#faf7f2'
BG_PANEL = '#ffffff'
TEXT_CLR = '#1c1917'
TEXT_DIM = '#57534e'
ACCENT   = '#d9532f'
ACCENT2  = '#1b6b4a'
GRID_CLR = '#e7e0d6'

PALETTE = [
    '#d9532f', '#c98a1c', '#1b6b4a', '#4f46e5', '#be185d',
    '#0e7490', '#ea580c', '#65a30d', '#7c3aed', '#0d9488',
    '#b45309', '#e11d48', '#2563eb', '#ca8a04', '#059669',
]


def _setup_ax(ax, title=''):
    ax.set_facecolor(BG_PANEL)
    ax.tick_params(colors=TEXT_CLR, labelsize=8.5)
    for spine in ax.spines.values():
        spine.set_color(GRID_CLR)
    ax.yaxis.label.set_color(TEXT_CLR)
    ax.xaxis.label.set_color(TEXT_CLR)
    if title:
        ax.set_title(title, color=TEXT_CLR, fontsize=10.5, fontweight='bold', pad=12)


def _save(fig, name='taxmate_chart') -> str:
    path = os.path.join(tempfile.gettempdir(), f'{name}_{uuid.uuid4().hex}.png')
    fig.savefig(path, dpi=135, bbox_inches='tight', pad_inches=0.25, facecolor=BG_DARK)
    plt.close(fig)
    return path


def _truncate(text: str, limit: int) -> str:
    text = str(text or '').strip()
    return (text[: limit - 1] + '…') if len(text) > limit else text


def _draw_legend_axis(ax, labels, values, colors, header_name='Category', sym='Rs. '):
    """
    Render a dedicated, non-overlapping table axis:
      ● Name                 <sym>X,XXX    XX.X%
    """
    ax.set_facecolor(BG_DARK)
    ax.axis('off')
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)

    total = sum(values) or 1
    max_rows = min(len(labels), 10)
    shown_labels = list(labels[:max_rows])
    shown_values = list(values[:max_rows])
    shown_colors = list(colors[:max_rows])

    if len(labels) > max_rows:
        other_sum = sum(values[max_rows:])
        shown_labels.append(f'+{len(labels) - max_rows} more')
        shown_values.append(other_sum)
        shown_colors.append('#a8a29e')

    y_header = 0.94
    ax.text(0.06, y_header, header_name, color=TEXT_DIM, fontsize=8.5, fontweight='bold', va='center')
    ax.text(0.77, y_header, 'Amount', color=TEXT_DIM, fontsize=8.5, fontweight='bold', va='center', ha='right')
    ax.text(0.99, y_header, '%', color=TEXT_DIM, fontsize=8.5, fontweight='bold', va='center', ha='right')
    ax.plot([0.02, 0.99], [0.89, 0.89], color=GRID_CLR, linewidth=1)

    n = len(shown_labels)
    step = min(0.115, 0.80 / max(n, 1))
    y = 0.82
    for lbl, val, col in zip(shown_labels, shown_values, shown_colors):
        pct = val / total * 100
        ax.plot(0.03, y, 'o', color=col, markersize=6.5)
        ax.text(0.075, y, _truncate(lbl, 20), color=TEXT_CLR, fontsize=8.3, va='center')
        ax.text(0.77, y, f'{sym}{val:,.0f}', color=TEXT_CLR, fontsize=8.3, va='center', ha='right')
        ax.text(0.99, y, f'{pct:.1f}%', color=col, fontsize=8.3, va='center', ha='right', fontweight='bold')
        y -= step


# ── Receipt-level chart (Dashboard) ──────────────────────────────────────────

def make_receipt_chart(
    line_categories: dict,
    vendor_category: str,
    total: float,
    label_type: str = 'Category',
    currency_symbol: str = 'Rs. ',
    currency_code: str = 'PKR',
) -> str | None:
    """
    3-column layout with zero text collisions:
      Col 0 : Donut chart with total in the center
      Col 1 : Dedicated legend table (Category/Item | Amount | %)
      Col 2 : Horizontal bar chart
    """
    data = dict(line_categories) if line_categories else {vendor_category: total}
    data = {k: float(v) for k, v in data.items() if float(v or 0) > 0}
    if not data or sum(data.values()) <= 0:
        return None

    # If item breakdown is below grand total (e.g. GST/tax excluded from line items),
    # show the tax/other delta so the chart total matches the KPI total.
    sum_items = sum(data.values())
    if total and (total - sum_items) > 1.0 and label_type == 'Item':
        data['GST / Taxes & Fees'] = round(total - sum_items, 2)

    sorted_items = sorted(data.items(), key=lambda x: -x[1])
    labels = [k for k, _ in sorted_items]
    values = [v for _, v in sorted_items]
    colors = [PALETTE[i % len(PALETTE)] for i in range(len(labels))]
    total_val = sum(values) or 1

    fig_h = max(4.6, min(7.8, len(labels) * 0.50 + 2.2))
    fig = plt.figure(figsize=(12.2, fig_h))
    fig.patch.set_facecolor(BG_DARK)

    # Clean 2-column layout (Donut | Horizontal Bar with exact Rs. + % labels)
    # eliminates redundant middle legend and guarantees zero label collisions.
    gs = gridspec.GridSpec(
        1, 2, figure=fig,
        width_ratios=[1.0, 1.75],
        left=0.02, right=0.98, top=0.88, bottom=0.13, wspace=0.52,
    )
    ax_pie = fig.add_subplot(gs[0])
    ax_bar = fig.add_subplot(gs[1])

    # ── Donut ────────────────────────────────────────────────────────────────
    ax_pie.set_facecolor(BG_DARK)
    ax_pie.pie(
        values, labels=None, autopct=None,
        colors=colors, startangle=90,
        wedgeprops=dict(edgecolor=BG_DARK, linewidth=2, width=0.46),
    )
    ax_pie.text(
        0, 0, f'Total\n{currency_symbol}{total_val:,.0f}',
        ha='center', va='center', color=TEXT_CLR,
        fontsize=10.5, fontweight='bold',
    )
    ax_pie.set_title('Spending Share', color=TEXT_CLR, fontsize=11, fontweight='bold', pad=10)

    # ── Horizontal Bar Chart ─────────────────────────────────────────────────
    bar_title = f'Category Breakdown ({currency_code})' if label_type == 'Category' else f'Item-wise Breakdown ({currency_code})'
    _setup_ax(ax_bar, bar_title)

    top_n = 10
    s_lbl = labels[:top_n]
    s_vals = values[:top_n]
    s_col = colors[:top_n]

    y_pos = np.arange(len(s_lbl))
    bar_height = 0.42 if len(s_lbl) <= 2 else 0.60
    bars = ax_bar.barh(y_pos, s_vals, color=s_col, edgecolor=BG_DARK, height=bar_height)
    ax_bar.set_yticks(y_pos)
    ax_bar.set_yticklabels([_truncate(l, 22) for l in s_lbl], fontsize=8.3, color=TEXT_CLR)
    ax_bar.invert_yaxis()
    if len(s_lbl) == 1:
        ax_bar.set_ylim(0.85, -0.85)
    elif len(s_lbl) == 2:
        ax_bar.set_ylim(1.75, -0.75)

    ax_bar.set_xlabel(f'Amount ({currency_code})', color=TEXT_CLR, fontsize=8.5)
    ax_bar.xaxis.grid(True, color=GRID_CLR, linewidth=0.5, linestyle='--')
    ax_bar.set_axisbelow(True)

    max_v = max(s_vals) if s_vals else 1
    for bar, val in zip(bars, s_vals):
        pct = val / total_val * 100
        ax_bar.text(
            bar.get_width() + max_v * 0.02,
            bar.get_y() + bar.get_height() / 2,
            f'{currency_symbol}{val:,.0f} ({pct:.1f}%)',
            va='center', color=TEXT_CLR, fontsize=8.2,
        )
    ax_bar.set_xlim(0, max_v * 1.42)

    return _save(fig, 'taxmate_receipt_chart')


# ── History-level chart (Expense History) ────────────────────────────────────

def make_history_chart(agg: dict, currency_symbol: str = 'Rs. ', currency_code: str = 'PKR') -> str | None:
    """
    5-panel history dashboard (3-row layout) with clean margins and zero label collisions.
    """
    if not agg:
        return None

    by_month    = agg.get('by_month', {})
    by_cat      = agg.get('by_category', {})
    line_cat    = agg.get('by_line_category', {})
    top_vendors = agg.get('top_vendors', {})
    total_spend = agg.get('total_spending', 0) or 1

    fig = plt.figure(figsize=(15.5, 14.5))
    fig.patch.set_facecolor(BG_DARK)
    gs = gridspec.GridSpec(
        3, 2, figure=fig,
        height_ratios=[1.05, 1.05, 1.05],
        hspace=0.48, wspace=0.32,
        left=0.07, right=0.95, top=0.95, bottom=0.05,
    )

    # ── Panel 0: Monthly Spending Trend (full width, bar + line) ─────────────
    ax0 = fig.add_subplot(gs[0, :])
    _setup_ax(ax0, f'Monthly Spending Trend ({currency_code})')

    if by_month:
        months_raw = sorted(by_month.keys())
        month_labels = []
        for m in months_raw:
            try:
                month_labels.append(datetime.strptime(m, '%Y-%m').strftime("%b '%y"))
            except ValueError:
                month_labels.append(m)

        monthly_vals = [by_month[m] for m in months_raw]
        cumulative   = list(np.cumsum(monthly_vals))
        x_idx        = np.arange(len(months_raw))

        # Keep single-month or few-month bars proportional instead of filling the whole width
        bar_w = 0.28 if len(x_idx) == 1 else (0.42 if len(x_idx) <= 3 else 0.58)
        ax0.bar(x_idx, monthly_vals, width=bar_w, color=ACCENT, alpha=0.88, edgecolor=BG_DARK, zorder=2)

        max_m = max(monthly_vals) if monthly_vals else 1
        max_c = max(cumulative) if cumulative else 1
        ax0.set_ylim(0, max_m * 1.32)
        if len(x_idx) == 1:
            ax0.set_xlim(-0.8, 0.8)
        elif len(x_idx) == 2:
            ax0.set_xlim(-0.6, 1.6)

        ax0b = ax0.twinx()
        ax0b.plot(x_idx, cumulative, color=ACCENT2, linewidth=2.4, marker='o', markersize=7, zorder=3)
        if len(x_idx) > 1:
            ax0b.fill_between(x_idx, cumulative, alpha=0.10, color=ACCENT2)
        ax0b.set_ylim(0, max_c * 1.32)
        ax0b.tick_params(colors=ACCENT2, labelsize=8.5)
        ax0b.set_ylabel(f'Cumulative ({currency_code})', color=ACCENT2, fontsize=8.5)
        for spine in ax0b.spines.values():
            spine.set_color(GRID_CLR)

        for xi, val in zip(x_idx, monthly_vals):
            ax0.text(
                xi, val + max_m * 0.04,
                f'{currency_symbol}{val:,.0f}', ha='center', va='bottom',
                color=TEXT_CLR, fontsize=8.5, fontweight='bold',
            )

        # Only annotate cumulative separately when there are multiple months (avoids colliding on 1-month view)
        if len(x_idx) > 1:
            for xi, val in zip(x_idx, cumulative):
                ax0b.annotate(
                    f'{currency_symbol}{val:,.0f}', (xi, val),
                    textcoords='offset points', xytext=(6, 6),
                    color=ACCENT2, fontsize=7.8, fontweight='bold',
                )

        ax0.set_xticks(x_idx)
        ax0.set_xticklabels(month_labels, rotation=18 if len(x_idx) > 4 else 0, ha='center', fontsize=9)
        ax0.set_ylabel(f'Monthly ({currency_code})', color=TEXT_CLR, fontsize=8.5)
        ax0.yaxis.grid(True, color=GRID_CLR, linewidth=0.5, linestyle='--')
        ax0.set_axisbelow(True)

        legend_items = [
            plt.Rectangle((0, 0), 1, 1, fc=ACCENT, alpha=0.88, label='Monthly spend'),
            Line2D([0], [0], color=ACCENT2, linewidth=2.2, marker='o', label='Cumulative'),
        ]
        ax0.legend(handles=legend_items, loc='upper right', frameon=True,
                   facecolor=BG_PANEL, edgecolor=GRID_CLR, labelcolor=TEXT_CLR, fontsize=8.5)
    else:
        ax0.text(0.5, 0.5, 'No monthly data yet.', ha='center', va='center',
                 transform=ax0.transAxes, color=TEXT_DIM, fontsize=10)

    # ── Panel 1: Spending by Category (sub-grid: donut + dedicated legend) ───
    sub1 = gs[1, 0].subgridspec(1, 2, width_ratios=[1.0, 1.15], wspace=0.08)
    ax1_pie = fig.add_subplot(sub1[0])
    ax1_leg = fig.add_subplot(sub1[1])
    ax1_pie.set_facecolor(BG_DARK)

    if by_cat and sum(by_cat.values()) > 0:
        cats   = list(by_cat.keys())
        c_vals = list(by_cat.values())
        c_cols = [PALETTE[i % len(PALETTE)] for i in range(len(cats))]
        ax1_pie.pie(
            c_vals, labels=None, autopct=None,
            colors=c_cols, startangle=90,
            wedgeprops=dict(edgecolor=BG_DARK, linewidth=1.8, width=0.48),
        )
        ax1_pie.text(0, 0, f'{len(cats)}\ncategories', ha='center', va='center',
                     color=TEXT_CLR, fontsize=9, fontweight='bold')
        ax1_pie.set_title('Spending by Category', color=TEXT_CLR, fontsize=10.5, fontweight='bold', pad=10)
        _draw_legend_axis(ax1_leg, cats, c_vals, c_cols, header_name='Category', sym=currency_symbol)
    else:
        ax1_leg.axis('off')
        ax1_pie.text(0.5, 0.5, 'No category data', ha='center', va='center',
                     transform=ax1_pie.transAxes, color=TEXT_DIM)

    # ── Panel 2: Cumulative Spending Over Time ───────────────────────────────
    ax2 = fig.add_subplot(gs[1, 1])
    _setup_ax(ax2, f'Cumulative Spending Over Time ({currency_code})')

    if by_month:
        months_raw = sorted(by_month.keys())
        month_labels2 = []
        for m in months_raw:
            try:
                month_labels2.append(datetime.strptime(m, '%Y-%m').strftime("%b '%y"))
            except ValueError:
                month_labels2.append(m)
        monthly_vals2 = [by_month[m] for m in months_raw]
        cumulative2   = list(np.cumsum(monthly_vals2))
        x2 = np.arange(len(months_raw))
        max_c2 = max(cumulative2) if cumulative2 else 1

        if len(x2) > 1:
            ax2.fill_between(x2, cumulative2, alpha=0.18, color=ACCENT2)
            ax2.plot(x2, cumulative2, color=ACCENT2, linewidth=2.5, marker='D', markersize=7.5, zorder=3)
        else:
            ax2.vlines(x2, 0, cumulative2, color=ACCENT2, linewidth=2.2, alpha=0.55)
            ax2.scatter(x2, cumulative2, color=ACCENT2, marker='D', s=75, zorder=4)
            ax2.set_xlim(-0.6, 0.6)

        ax2.set_ylim(0, max_c2 * 1.35)
        for xi, val, mv in zip(x2, cumulative2, monthly_vals2):
            ax2.annotate(
                f'{currency_symbol}{val:,.0f}\n(+{mv:,.0f})',
                (xi, val), textcoords='offset points', xytext=(0, 10),
                ha='center', va='bottom', color=TEXT_CLR, fontsize=8, fontweight='bold',
            )
        ax2.set_xticks(x2)
        ax2.set_xticklabels(month_labels2, rotation=18 if len(x2) > 4 else 0, ha='center', fontsize=8.5)
        ax2.set_ylabel(currency_code, color=TEXT_CLR, fontsize=8.5)
        ax2.yaxis.grid(True, color=GRID_CLR, linewidth=0.5, linestyle='--')
        ax2.set_axisbelow(True)
    else:
        ax2.text(0.5, 0.5, 'No monthly trend data yet.', ha='center', va='center',
                 transform=ax2.transAxes, color=TEXT_DIM, fontsize=9)

    # ── Panel 3: Product / Category Breakdown ────────────────────────────────
    ax3 = fig.add_subplot(gs[2, 0])
    chart_data  = line_cat if line_cat else by_cat
    chart_title = 'Product Breakdown (Top Items)' if line_cat else 'Category Breakdown'
    _setup_ax(ax3, chart_title)

    if chart_data:
        items  = sorted(chart_data.items(), key=lambda x: -x[1])[:10]
        lbl3   = [i[0] for i in items]
        val3   = [i[1] for i in items]
        col3   = [PALETTE[i % len(PALETTE)] for i in range(len(lbl3))]
        total3 = sum(val3) or 1

        y3 = np.arange(len(lbl3))
        bars3 = ax3.barh(y3, val3, color=col3, edgecolor=BG_DARK, height=0.58)
        ax3.set_yticks(y3)
        ax3.set_yticklabels([_truncate(l, 22) for l in lbl3], fontsize=8.2, color=TEXT_CLR)
        ax3.invert_yaxis()
        if len(lbl3) == 1:
            ax3.set_ylim(0.85, -0.85)
        ax3.set_xlabel(f'Amount ({currency_code})', color=TEXT_CLR, fontsize=8.5)
        ax3.xaxis.grid(True, color=GRID_CLR, linewidth=0.5, linestyle='--')
        ax3.set_axisbelow(True)
        max3 = max(val3) if val3 else 1
        for bar, v in zip(bars3, val3):
            pct = v / total3 * 100
            ax3.text(bar.get_width() + max3 * 0.02, bar.get_y() + bar.get_height() / 2,
                     f'{currency_symbol}{v:,.0f} ({pct:.1f}%)', va='center', color=TEXT_CLR, fontsize=8)
        ax3.set_xlim(0, max3 * 1.48)
    else:
        ax3.text(0.5, 0.5, 'No product data', ha='center', va='center',
                 transform=ax3.transAxes, color=TEXT_DIM)

    # ── Panel 4: Top Vendors ─────────────────────────────────────────────────
    ax4 = fig.add_subplot(gs[2, 1])
    _setup_ax(ax4, 'Top Vendors — Amount & Share of Total')

    if top_vendors:
        v_items  = sorted(top_vendors.items(), key=lambda x: -x[1])[:8]
        v_labels = [i[0] for i in v_items]
        v_values = [i[1] for i in v_items]
        v_colors = [PALETTE[i % len(PALETTE)] for i in range(len(v_labels))]

        yv = np.arange(len(v_labels))
        barsv = ax4.barh(yv, v_values, color=v_colors, edgecolor=BG_DARK, height=0.58)
        ax4.set_yticks(yv)
        ax4.set_yticklabels([_truncate(l, 22) for l in v_labels], fontsize=8.2, color=TEXT_CLR)
        ax4.invert_yaxis()
        if len(v_labels) == 1:
            ax4.set_ylim(0.85, -0.85)
        ax4.set_xlabel(f'Amount ({currency_code})', color=TEXT_CLR, fontsize=8.5)
        ax4.xaxis.grid(True, color=GRID_CLR, linewidth=0.5, linestyle='--')
        ax4.set_axisbelow(True)
        max_v = max(v_values) if v_values else 1
        for bar, v in zip(barsv, v_values):
            pct = v / total_spend * 100
            ax4.text(bar.get_width() + max_v * 0.02, bar.get_y() + bar.get_height() / 2,
                     f'{currency_symbol}{v:,.0f} ({pct:.1f}%)', va='center', color=TEXT_CLR, fontsize=8)
        ax4.set_xlim(0, max_v * 1.48)

        receipt_count = agg.get('receipt_count', 0)
        ax4.text(0.98, 0.03, f'{receipt_count} receipt(s) total',
                 transform=ax4.transAxes, ha='right', va='bottom',
                 color=TEXT_DIM, fontsize=7.8)
    else:
        ax4.text(0.5, 0.5, 'No vendor data', ha='center', va='center',
                 transform=ax4.transAxes, color=TEXT_DIM)

    return _save(fig, 'taxmate_history_chart')


def make_chart(by_category: dict) -> str | None:
    if not by_category or sum(by_category.values()) == 0:
        return None
    top_cat = max(by_category, key=by_category.get)
    total = sum(by_category.values())
    return make_receipt_chart(by_category, top_cat, total, label_type='Category')
