"""
Charting – all Matplotlib figures for TaxMate AI.

make_receipt_chart(line_categories, vendor_category, total)
    → Single-receipt breakdown:
      - Donut chart (no overlapping labels)
      - Horizontal bar with percentage column beside it

make_history_chart(agg)
    → 5-panel history dashboard:
      [0] Monthly spending trend – combined bar + line (time-series)
      [1] Spending by Category – donut with exterior labels
      [2] Cumulative spending line
      [3] Product Category Breakdown – horizontal bar
      [4] Top Vendors – horizontal bar with amount + % labels
"""

import os
import tempfile
import uuid
from datetime import datetime

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import matplotlib.ticker as mticker
import numpy as np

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
    ax.tick_params(colors=TEXT_CLR, labelsize=8)
    for spine in ax.spines.values():
        spine.set_color(GRID_CLR)
    ax.yaxis.label.set_color(TEXT_CLR)
    ax.xaxis.label.set_color(TEXT_CLR)
    if title:
        ax.set_title(title, color=TEXT_CLR, fontsize=10, fontweight='bold', pad=8)


def _save(fig, name='taxmate_chart') -> str:
    path = os.path.join(tempfile.gettempdir(), f'{name}_{uuid.uuid4().hex}.png')
    fig.savefig(path, dpi=130, bbox_inches='tight', facecolor=BG_DARK)
    plt.close(fig)
    return path


def _pct_table(ax, labels, values, colors):
    """
    Draw a compact percentage table on the right side of a donut axis.
    Each row: ● label   Rs.X,XXX   XX.X%
    """
    total = sum(values) or 1
    y = 0.98
    dy = min(0.13, 0.96 / max(len(labels), 1))
    ax.text(1.05, y + dy * 0.6, 'Item', transform=ax.transAxes,
            color=TEXT_DIM, fontsize=7, fontweight='bold', va='top')
    ax.text(1.38, y + dy * 0.6, 'Amount', transform=ax.transAxes,
            color=TEXT_DIM, fontsize=7, fontweight='bold', va='top', ha='right')
    ax.text(1.52, y + dy * 0.6, '%', transform=ax.transAxes,
            color=TEXT_DIM, fontsize=7, fontweight='bold', va='top', ha='right')
    for lbl, val, col in zip(labels, values, colors):
        pct = val / total * 100
        ax.plot(1.04, y, 'o', transform=ax.transAxes,
                color=col, markersize=6, clip_on=False)
        short = (lbl[:18] + '…') if len(lbl) > 18 else lbl
        ax.text(1.07, y, short, transform=ax.transAxes,
                color=TEXT_CLR, fontsize=7, va='center')
        ax.text(1.38, y, f'Rs.{val:,.0f}', transform=ax.transAxes,
                color=TEXT_CLR, fontsize=7, va='center', ha='right')
        ax.text(1.52, y, f'{pct:.1f}%', transform=ax.transAxes,
                color=col, fontsize=7, va='center', ha='right', fontweight='bold')
        y -= dy


# ── Receipt-level chart (Dashboard) ──────────────────────────────────────────

def make_receipt_chart(line_categories: dict, vendor_category: str, total: float) -> str:
    """
    Left panel  : donut chart — no overlapping labels; a clean percentage
                  table is drawn to the right of the donut.
    Right panel : horizontal bar with value labels + percentage column.
    """
    data = line_categories if line_categories else {vendor_category: total}
    if not data or sum(data.values()) <= 0:
        return None

    labels = list(data.keys())
    values = list(data.values())
    colors = [PALETTE[i % len(PALETTE)] for i in range(len(labels))]
    total_val = sum(values) or 1

    has_items = len(labels) >= 1

    if has_items:
        # Wide figure: donut + pct table + bar chart
        fig = plt.figure(figsize=(16, max(5, len(labels) * 0.55 + 2)))
        fig.patch.set_facecolor(BG_DARK)
        # donut takes left 35%, bar takes right 65%
        gs = gridspec.GridSpec(1, 2, figure=fig, width_ratios=[1, 1.4],
                               left=0.02, right=0.96, wspace=0.55)
        ax_pie = fig.add_subplot(gs[0])
        ax_bar = fig.add_subplot(gs[1])
    else:
        fig, ax_pie = plt.subplots(1, 1, figsize=(7, 5))
        fig.patch.set_facecolor(BG_DARK)
        ax_bar = None

    # ── Donut (no autopct to avoid overlap) ─────────────────────────────────
    ax_pie.set_facecolor(BG_DARK)
    wedges, _ = ax_pie.pie(
        values, labels=None, autopct=None,
        colors=colors, startangle=90,
        wedgeprops=dict(edgecolor=BG_DARK, linewidth=2, width=0.55),  # donut
    )
    # Centre total label
    ax_pie.text(0, 0, f'Rs.\n{total_val:,.0f}',
                ha='center', va='center', color=TEXT_CLR,
                fontsize=9, fontweight='bold')
    title = 'Spending Breakdown' if has_items else f'{vendor_category} Receipt'
    ax_pie.set_title(title, color=TEXT_CLR, fontsize=11, fontweight='bold', pad=10)

    # Percentage table beside the donut
    _pct_table(ax_pie, labels, values, colors)

    # ── Horizontal bar ───────────────────────────────────────────────────────
    if ax_bar is not None:
        _setup_ax(ax_bar, 'Item-wise Amounts (PKR)')
        # Sort largest first
        sorted_pairs = sorted(zip(values, labels, colors), reverse=True)
        s_vals = [p[0] for p in sorted_pairs]
        s_lbl  = [p[1] for p in sorted_pairs]
        s_col  = [p[2] for p in sorted_pairs]

        y_pos = range(len(s_lbl))
        bars = ax_bar.barh(list(y_pos), s_vals, color=s_col,
                           edgecolor=BG_DARK, height=0.6)
        ax_bar.set_yticks(list(y_pos))
        ax_bar.set_yticklabels(
            [(l[:22] + '…') if len(l) > 22 else l for l in s_lbl],
            fontsize=7.5, color=TEXT_CLR,
        )
        ax_bar.invert_yaxis()
        ax_bar.set_xlabel('Amount (PKR)', color=TEXT_CLR, fontsize=8)
        ax_bar.xaxis.grid(True, color=GRID_CLR, linewidth=0.4, linestyle='--')
        ax_bar.set_axisbelow(True)
        max_v = max(s_vals) if s_vals else 1
        for bar, val in zip(bars, s_vals):
            pct = val / total_val * 100
            ax_bar.text(
                bar.get_width() + max_v * 0.01,
                bar.get_y() + bar.get_height() / 2,
                f'Rs. {val:,.0f}  ({pct:.1f}%)',
                va='center', color=TEXT_CLR, fontsize=7.5,
            )
        # Extra right margin for labels
        ax_bar.set_xlim(right=max_v * 1.35)

    plt.tight_layout(pad=1.5)
    return _save(fig, 'taxmate_receipt_chart')


# ── History-level chart (Expense History) ────────────────────────────────────

def make_history_chart(agg: dict) -> str:
    """
    5-panel history dashboard (3-row layout):
      Row 0 (full width) : Monthly spending trend — bars + overlay line + markers
      Row 1 left         : Spending by Category  — donut + exterior pct table
      Row 1 right        : Cumulative spending over time (line area chart)
      Row 2 left         : Product Category Breakdown — horizontal bar
      Row 2 right        : Top Vendors — horizontal bar with % labels
    """
    if not agg:
        return None

    by_month    = agg.get('by_month', {})
    by_cat      = agg.get('by_category', {})
    line_cat    = agg.get('by_line_category', {})
    top_vendors = agg.get('top_vendors', {})
    total_spend = agg.get('total_spending', 0) or 1

    fig = plt.figure(figsize=(16, 14))
    fig.patch.set_facecolor(BG_DARK)
    gs = gridspec.GridSpec(
        3, 2, figure=fig,
        height_ratios=[1.1, 1, 1],
        hspace=0.55, wspace=0.40,
        left=0.06, right=0.97, top=0.95, bottom=0.05,
    )

    # ── Panel 0: Monthly Spending Trend (full width, bar + line) ─────────────
    ax0 = fig.add_subplot(gs[0, :])
    _setup_ax(ax0, 'Monthly Spending Trend (PKR)  —  bars = monthly, line = cumulative')

    if by_month:
        months_raw   = sorted(by_month.keys())
        month_labels = []
        for m in months_raw:
            try:
                month_labels.append(datetime.strptime(m, '%Y-%m').strftime("%b '%y"))
            except ValueError:
                month_labels.append(m)

        monthly_vals = [by_month[m] for m in months_raw]
        cumulative   = list(np.cumsum(monthly_vals))
        x_idx        = np.arange(len(months_raw))

        # Bars (monthly)
        bar_w = max(0.35, min(0.6, 0.8 / max(len(x_idx), 1)))
        bars = ax0.bar(x_idx, monthly_vals, width=bar_w,
                       color=ACCENT, alpha=0.85, edgecolor=BG_DARK, zorder=2)

        # Line (cumulative) on twin axis
        ax0b = ax0.twinx()
        ax0b.set_facecolor(BG_PANEL)
        ax0b.plot(x_idx, cumulative, color=ACCENT2, linewidth=2.5,
                  marker='o', markersize=7, zorder=3, label='Cumulative')
        ax0b.fill_between(x_idx, cumulative, alpha=0.12, color=ACCENT2)
        ax0b.tick_params(colors=ACCENT2, labelsize=8)
        ax0b.set_ylabel('Cumulative (PKR)', color=ACCENT2, fontsize=8)
        ax0b.yaxis.label.set_color(ACCENT2)
        for spine in ax0b.spines.values():
            spine.set_color(GRID_CLR)

        # Annotate each bar with monthly amount
        max_m = max(monthly_vals) if monthly_vals else 1
        for xi, val in zip(x_idx, monthly_vals):
            ax0.text(xi, val + max_m * 0.015,
                     f'Rs.{val:,.0f}', ha='center', va='bottom',
                     color=TEXT_CLR, fontsize=8, fontweight='bold')

        # Annotate cumulative markers
        for xi, val in zip(x_idx, cumulative):
            ax0b.text(xi, val, f' {val:,.0f}', va='bottom', ha='left',
                      color=ACCENT2, fontsize=7)

        ax0.set_xticks(x_idx)
        ax0.set_xticklabels(month_labels, rotation=25, ha='right', fontsize=9)
        ax0.set_ylabel('Monthly (PKR)', color=TEXT_CLR, fontsize=8)
        ax0.yaxis.grid(True, color=GRID_CLR, linewidth=0.4, linestyle='--')
        ax0.set_axisbelow(True)

        # Legend
        from matplotlib.lines import Line2D
        legend_items = [
            plt.Rectangle((0, 0), 1, 1, fc=ACCENT, alpha=0.85, label='Monthly spend'),
            Line2D([0], [0], color=ACCENT2, linewidth=2, marker='o', label='Cumulative'),
        ]
        ax0.legend(handles=legend_items, loc='upper left',
                   frameon=False, labelcolor=TEXT_CLR, fontsize=8)
    else:
        ax0.text(0.5, 0.5, 'No monthly data yet.\nUpload receipts across different months to see the trend.',
                 ha='center', va='center', transform=ax0.transAxes,
                 color=TEXT_DIM, fontsize=10)

    # ── Panel 1: Spending by Category (donut + exterior pct table) ───────────
    ax1 = fig.add_subplot(gs[1, 0])
    ax1.set_facecolor(BG_DARK)

    if by_cat and sum(by_cat.values()) > 0:
        cats   = list(by_cat.keys())
        c_vals = list(by_cat.values())
        c_cols = [PALETTE[i % len(PALETTE)] for i in range(len(cats))]
        ax1.pie(
            c_vals, labels=None, autopct=None,
            colors=c_cols, startangle=90,
            wedgeprops=dict(edgecolor=BG_DARK, linewidth=1.5, width=0.5),
        )
        ax1.text(0, 0, f'{len(cats)}\ncategories',
                 ha='center', va='center', color=TEXT_CLR, fontsize=8)
        ax1.set_title('Spending by Category', color=TEXT_CLR,
                      fontsize=10, fontweight='bold', pad=8)
        _pct_table(ax1, cats, c_vals, c_cols)
    else:
        ax1.text(0.5, 0.5, 'No category data', ha='center', va='center',
                 transform=ax1.transAxes, color=TEXT_DIM)

    # ── Panel 2: Cumulative spending over time (line area) ───────────────────
    ax2 = fig.add_subplot(gs[1, 1])
    _setup_ax(ax2, 'Cumulative Spending Over Time (PKR)')

    if by_month and len(by_month) > 0:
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

        ax2.fill_between(x2, cumulative2, alpha=0.25, color=ACCENT2)
        ax2.plot(x2, cumulative2, color=ACCENT2, linewidth=2.5,
                 marker='D', markersize=8, zorder=3)
        ax2.scatter(x2, cumulative2, color=ACCENT2, s=60, zorder=4)

        for xi, val, mv in zip(x2, cumulative2, monthly_vals2):
            ax2.annotate(
                f'Rs.{val:,.0f}\n(+{mv:,.0f})',
                (xi, val), textcoords='offset points', xytext=(0, 10),
                ha='center', color=TEXT_CLR, fontsize=7,
            )
        ax2.set_xticks(x2)
        ax2.set_xticklabels(month_labels2, rotation=25, ha='right', fontsize=8)
        ax2.set_ylabel('PKR', color=TEXT_CLR, fontsize=8)
        ax2.yaxis.grid(True, color=GRID_CLR, linewidth=0.4, linestyle='--')
        ax2.set_axisbelow(True)
        # Colour the area under differently per month
        for i in range(len(x2) - 1):
            ax2.fill_between([x2[i], x2[i+1]],
                             [cumulative2[i], cumulative2[i+1]],
                             alpha=0.08, color=PALETTE[i % len(PALETTE)])
    else:
        ax2.text(0.5, 0.5, 'Upload receipts across multiple months\nto see cumulative trend.',
                 ha='center', va='center', transform=ax2.transAxes,
                 color=TEXT_DIM, fontsize=9)

    # ── Panel 3: Product Category Breakdown ──────────────────────────────────
    ax3 = fig.add_subplot(gs[2, 0])
    chart_data  = line_cat if line_cat else by_cat
    chart_title = 'Product Breakdown (Top Items)' if line_cat else 'Category Breakdown'
    _setup_ax(ax3, chart_title)

    if chart_data:
        top_n  = 10
        items  = sorted(chart_data.items(), key=lambda x: -x[1])[:top_n]
        lbl3   = [i[0] for i in items]
        val3   = [i[1] for i in items]
        col3   = [PALETTE[i % len(PALETTE)] for i in range(len(lbl3))]
        total3 = sum(val3) or 1

        y3 = np.arange(len(lbl3))
        bars3 = ax3.barh(y3, val3, color=col3, edgecolor=BG_DARK, height=0.6)
        ax3.set_yticks(y3)
        ax3.set_yticklabels(
            [(l[:20] + '…') if len(l) > 20 else l for l in lbl3],
            fontsize=8, color=TEXT_CLR,
        )
        ax3.invert_yaxis()
        ax3.set_xlabel('Amount (PKR)', color=TEXT_CLR, fontsize=8)
        ax3.xaxis.grid(True, color=GRID_CLR, linewidth=0.4, linestyle='--')
        ax3.set_axisbelow(True)
        max3 = max(val3) if val3 else 1
        for bar, v in zip(bars3, val3):
            pct = v / total3 * 100
            ax3.text(bar.get_width() + max3 * 0.01,
                     bar.get_y() + bar.get_height() / 2,
                     f'Rs.{v:,.0f}  {pct:.1f}%',
                     va='center', color=TEXT_CLR, fontsize=7.5)
        ax3.set_xlim(right=max3 * 1.45)
    else:
        ax3.text(0.5, 0.5, 'No product data', ha='center', va='center',
                 transform=ax3.transAxes, color=TEXT_DIM)

    # ── Panel 4: Top Vendors ──────────────────────────────────────────────────
    ax4 = fig.add_subplot(gs[2, 1])
    _setup_ax(ax4, 'Top Vendors  —  Amount & Share of Total')

    if top_vendors:
        v_items  = sorted(top_vendors.items(), key=lambda x: -x[1])[:8]
        v_labels = [i[0] for i in v_items]
        v_values = [i[1] for i in v_items]
        v_colors = [PALETTE[i % len(PALETTE)] for i in range(len(v_labels))]
        v_total  = total_spend

        yv = np.arange(len(v_labels))
        barsv = ax4.barh(yv, v_values, color=v_colors, edgecolor=BG_DARK, height=0.6)
        ax4.set_yticks(yv)
        ax4.set_yticklabels(
            [(l[:20] + '…') if len(l) > 20 else l for l in v_labels],
            fontsize=8, color=TEXT_CLR,
        )
        ax4.invert_yaxis()
        ax4.set_xlabel('Amount (PKR)', color=TEXT_CLR, fontsize=8)
        ax4.xaxis.grid(True, color=GRID_CLR, linewidth=0.4, linestyle='--')
        ax4.set_axisbelow(True)
        max_v = max(v_values) if v_values else 1
        for bar, v, col in zip(barsv, v_values, v_colors):
            pct = v / v_total * 100
            ax4.text(bar.get_width() + max_v * 0.01,
                     bar.get_y() + bar.get_height() / 2,
                     f'Rs.{v:,.0f}  ({pct:.1f}% of total)',
                     va='center', color=TEXT_CLR, fontsize=7.5)
        ax4.set_xlim(right=max_v * 1.55)

        # Add a mini receipt count annotation in top-right corner
        receipt_count = agg.get('receipt_count', 0)
        ax4.text(0.98, 0.02, f'{receipt_count} receipt(s) total',
                 transform=ax4.transAxes, ha='right', va='bottom',
                 color=TEXT_DIM, fontsize=7)
    else:
        ax4.text(0.5, 0.5, 'No vendor data', ha='center', va='center',
                 transform=ax4.transAxes, color=TEXT_DIM)

    return _save(fig, 'taxmate_history_chart')


# ── Backward-compat shim ──────────────────────────────────────────────────────

def make_chart(by_category: dict) -> str:
    """Legacy single-category chart kept for backward compatibility."""
    if not by_category or sum(by_category.values()) == 0:
        return None
    top_cat = max(by_category, key=by_category.get)
    total = sum(by_category.values())
    return make_receipt_chart(by_category, top_cat, total)
