"""
PDF & CSV utilities for TaxMate AI:
  - render_pdf_first_page_to_jpeg(pdf_bytes) via pypdfium2
  - build_csv_export(entries, country)
  - build_pdf_tax_pack(entries, country, tax_res, deductibles, chart_bytes) via Matplotlib PdfPages
"""

import csv
import io
from datetime import datetime

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from PIL import Image
import pypdfium2 as pdfium


def render_pdf_first_page_to_jpeg(pdf_bytes: bytes, max_dim: int = 1800) -> bytes:
    """Validate and render page 1 of a PDF invoice into JPEG bytes for Vision OCR & archiving."""
    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        if len(doc) < 1:
            raise ValueError('PDF has no pages.')
        page = doc[0]
        bitmap = page.render(scale=2.0)
        img = bitmap.to_pil().convert('RGB')
        if max(img.size) > max_dim:
            ratio = max_dim / max(img.size)
            img = img.resize(
                (int(img.size[0] * ratio), int(img.size[1] * ratio)),
                Image.Resampling.LANCZOS,
            )
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=88, optimize=True)
        return buf.getvalue()
    finally:
        doc.close()


def build_csv_export(entries: list[dict], country: dict) -> str:
    """Generate a UTF-8 CSV (with BOM for Excel) of the user's receipts for the active country."""
    buf = io.StringIO()
    buf.write('\ufeff')
    writer = csv.writer(buf)
    tax_lbl = country.get('sales_tax_label', 'Tax')
    writer.writerow([
        'Date', 'Vendor', 'Category',
        f"Total ({country['currency_code']})",
        f"{tax_lbl} ({country['currency_code']})",
        f"Net ({country['currency_code']})",
        'Country', 'Currency', 'Receipt Attached',
    ])
    for e in reversed(entries):
        writer.writerow([
            e.get('date', ''),
            e.get('vendor', ''),
            e.get('category', 'Other'),
            f"{float(e.get('total_amount', 0)):.2f}",
            f"{float(e.get('gst_amount', 0)):.2f}",
            f"{float(e.get('net_amount', 0)):.2f}",
            e.get('country_code', country['code']),
            e.get('currency_code', country['currency_code']),
            'Yes' if e.get('receipt_file') else 'No',
        ])
    return buf.getvalue()


def build_pdf_tax_pack(
    entries: list[dict],
    country: dict,
    tax_res: dict,
    deductibles: dict,
    chart_bytes: bytes | None = None,
) -> bytes:
    """Generate a clean, printable multi-page PDF Tax Pack using Matplotlib PdfPages."""
    sym = country['currency_symbol']
    curr = country['currency_code']
    tax_lbl = country['sales_tax_label']
    total_spend = sum(float(e.get('total_amount', 0) or 0) for e in entries)
    total_tax_paid = sum(float(e.get('gst_amount', 0) or 0) for e in entries)

    out = io.BytesIO()
    with PdfPages(out) as pdf:
        # ── Page 1: Tax Summary & Bracket Breakdown ──────────────────────────
        fig = plt.figure(figsize=(8.27, 11.69))  # A4 portrait
        fig.patch.set_facecolor('#ffffff')
        ax = fig.add_axes([0.07, 0.05, 0.86, 0.90])
        ax.axis('off')
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)

        ax.text(0.0, 0.97, 'TaxMate — Personal Tax Pack', fontsize=18, fontweight='bold', color='#1c1917', va='top')
        ax.text(
            0.0, 0.935,
            f"{country['name']} ({country['authority_full']})  ·  Tax Year {country['tax_year']}  ·  Generated {datetime.now().strftime('%Y-%m-%d')}",
            fontsize=9, color='#57534e', va='top',
        )
        ax.plot([0, 1], [0.912, 0.912], color='#d9532f', linewidth=2)

        # KPI summary block
        summary_rows = [
            ('Filing Profile', f"{tax_res.get('filing_status', 'single').title()} · {tax_res.get('worker_type', 'salaried').replace('_', ' ').title()}"),
            ('Annual Income', f"{sym}{tax_res.get('annual_income', 0):,.2f} ({curr})"),
            ('Taxable Income', f"{sym}{tax_res.get('taxable_income', 0):,.2f}"),
            ('Estimated Annual Tax', f"{sym}{tax_res.get('annual_tax', 0):,.2f}  ({tax_res.get('effective_rate', 0)}% effective)"),
            ('Estimated Monthly Tax', f"{sym}{tax_res.get('monthly_tax', 0):,.2f}"),
            ('Receipts Recorded', f"{len(entries)} entries · Total Spend: {sym}{total_spend:,.2f} · {tax_lbl} Paid: {sym}{total_tax_paid:,.2f}"),
        ]
        y = 0.885
        ax.text(0.0, y, '1. Executive Summary', fontsize=12, fontweight='bold', color='#1c1917', va='top')
        y -= 0.032
        for k, v in summary_rows:
            ax.text(0.01, y, k, fontsize=9.2, fontweight='bold', color='#57534e', va='top')
            ax.text(0.32, y, v, fontsize=9.2, color='#1c1917', va='top')
            y -= 0.028

        # Bracket breakdown
        y -= 0.02
        ax.text(0.0, y, f"2. {country['authority']} Bracket Breakdown", fontsize=12, fontweight='bold', color='#1c1917', va='top')
        y -= 0.03
        ax.text(0.01, y, 'Bracket', fontsize=8.8, fontweight='bold', color='#78716c', va='top')
        ax.text(0.62, y, 'Rate', fontsize=8.8, fontweight='bold', color='#78716c', va='top', ha='right')
        ax.text(0.98, y, f'Tax ({curr})', fontsize=8.8, fontweight='bold', color='#78716c', va='top', ha='right')
        y -= 0.018
        ax.plot([0, 1], [y, y], color='#e7e0d6', linewidth=1)
        y -= 0.016

        for slab in tax_res.get('slab_breakdown', [])[:14]:
            ax.text(0.01, y, str(slab['slab'])[:44], fontsize=8.8, color='#1c1917', va='top')
            ax.text(0.62, y, str(slab['rate']), fontsize=8.8, color='#57534e', va='top', ha='right')
            ax.text(0.98, y, f"{sym}{float(slab['tax']):,.2f}", fontsize=8.8, color='#1c1917', va='top', ha='right')
            y -= 0.025

        # Deductibles
        if deductibles and y > 0.22:
            y -= 0.02
            ax.text(0.0, y, '3. Potentially Deductible Expenses', fontsize=12, fontweight='bold', color='#1c1917', va='top')
            y -= 0.03
            for cat, item in deductibles.items():
                ax.text(
                    0.01, y,
                    f"{cat}: Spent {sym}{item['total_spent']:,.2f}  →  Est. Deductible {sym}{item['deductible_amt']:,.2f} ({item['deductible_pct']})",
                    fontsize=8.8, color='#1b6b4a', va='top',
                )
                y -= 0.025

        # Filing notes at bottom
        y = min(y - 0.025, 0.20)
        ax.plot([0, 1], [y + 0.012, y + 0.012], color='#e7e0d6', linewidth=1)
        ax.text(0.0, y, f"Filing Notes & Disclaimer (Last verified: {country.get('last_verified', '2026-11-29')})", fontsize=9.5, fontweight='bold', color='#57534e', va='top')
        y -= 0.024
        ax.text(0.01, y, '• Estimate only — not formal legal or professional tax advice. Verify against official authority filings.', fontsize=8, fontweight='bold', color='#be123c', va='top')
        y -= 0.022
        for note in (country.get('notes') or [])[:3]:
            if y < 0.03:
                break
            ax.text(0.01, y, f"• {note[:105]}", fontsize=8, color='#57534e', va='top')
            y -= 0.022

        pdf.savefig(fig)
        plt.close(fig)

        # ── Page 2: Spending Chart (if available) ────────────────────────────
        if chart_bytes:
            try:
                chart_img = Image.open(io.BytesIO(chart_bytes)).convert('RGB')
                fig_c = plt.figure(figsize=(8.27, 11.69))
                fig_c.patch.set_facecolor('#ffffff')
                fig_c.suptitle(f"{country['name']} Spending Overview ({curr})", fontsize=14, fontweight='bold', color='#1c1917', y=0.95)
                ax_c = fig_c.add_axes([0.05, 0.12, 0.90, 0.78])
                ax_c.imshow(chart_img)
                ax_c.axis('off')
                pdf.savefig(fig_c)
                plt.close(fig_c)
            except Exception:
                pass

        # ── Page 3+: Itemized Receipt Ledger ─────────────────────────────────
        if entries:
            ordered = list(reversed(entries))
            per_page = 30
            for page_idx in range(0, len(ordered), per_page):
                chunk = ordered[page_idx : page_idx + per_page]
                fig_t = plt.figure(figsize=(8.27, 11.69))
                fig_t.patch.set_facecolor('#ffffff')
                ax_t = fig_t.add_axes([0.06, 0.05, 0.88, 0.90])
                ax_t.axis('off')
                ax_t.set_xlim(0, 1)
                ax_t.set_ylim(0, 1)

                ax_t.text(0.0, 0.97, f"Itemized Receipt Ledger ({country['name']} · {curr})", fontsize=14, fontweight='bold', color='#1c1917', va='top')
                ax_t.text(0.0, 0.94, f"Entries {page_idx + 1}–{page_idx + len(chunk)} of {len(ordered)}", fontsize=8.8, color='#57534e', va='top')
                y = 0.905
                ax_t.text(0.00, y, 'Date', fontsize=8.5, fontweight='bold', color='#78716c', va='top')
                ax_t.text(0.15, y, 'Vendor', fontsize=8.5, fontweight='bold', color='#78716c', va='top')
                ax_t.text(0.52, y, 'Category', fontsize=8.5, fontweight='bold', color='#78716c', va='top')
                ax_t.text(0.80, y, 'Total', fontsize=8.5, fontweight='bold', color='#78716c', va='top', ha='right')
                ax_t.text(0.99, y, tax_lbl[:10], fontsize=8.5, fontweight='bold', color='#78716c', va='top', ha='right')
                y -= 0.018
                ax_t.plot([0, 1], [y, y], color='#e7e0d6', linewidth=1)
                y -= 0.016

                for e in chunk:
                    ax_t.text(0.00, y, str(e.get('date', ''))[:10], fontsize=8.2, color='#57534e', va='top')
                    ax_t.text(0.15, y, str(e.get('vendor', ''))[:28], fontsize=8.2, color='#1c1917', va='top')
                    ax_t.text(0.52, y, str(e.get('category', 'Other'))[:18], fontsize=8.2, color='#57534e', va='top')
                    ax_t.text(0.80, y, f"{sym}{float(e.get('total_amount', 0)):,.2f}", fontsize=8.2, color='#1c1917', va='top', ha='right')
                    ax_t.text(0.99, y, f"{sym}{float(e.get('gst_amount', 0)):,.2f}", fontsize=8.2, color='#57534e', va='top', ha='right')
                    y -= 0.027

                pdf.savefig(fig_t)
                plt.close(fig_t)

    return out.getvalue()
