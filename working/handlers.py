import json
import os
from datetime import datetime

import pandas as pd
from groq import Groq

try:
    import gradio as gr
except ImportError:
    gr = None


def _gr_update(**kwargs):
    return gr.update(**kwargs) if gr is not None else kwargs

from .categorizer import categorize_line_items, categorize_vendor, extract_line_items_direct
from .charting import make_receipt_chart, make_history_chart
from .config import (
    DEFAULT_ANNUAL_INCOME, USE_PREPROCESSED_JSON, FBR_SLABS,
    GROQ_MODEL, GROQ_VISION_MODEL, GROQ_API_KEY, JSON_FOLDER,
)
from .countries import DEFAULT_COUNTRY_CODE, get_country
from .history_manager import get_history_manager
from .json_loader import load_structured_from_json
from .llm_parser import parse_receipt_image_with_groq, parse_receipt_with_llm
from .tax_engine import compute_tax, find_deductibles


# ── Main receipt processor ────────────────────────────────────────────────────

def process_images(images, annual_income_input, state: dict, request=None):
    session_id = request.session_hash if request else 'default'
    history_mgr = get_history_manager(session_id)

    if state is None:
        state = {'tax_result': {}, 'deductibles': {}}

    if not images:
        return 'No images uploaded.', None, '', pd.DataFrame(), _no_change_dropdown(), state

    rows = []

    for index, image_obj in enumerate(images):
        try:
            result = None

            # ── Extract file path from whatever Gradio passes ────────────────
            # gr.File(type='filepath') returns a plain string path.
            # Older Gradio may return dicts or objects with .name / .path.
            if isinstance(image_obj, str):
                image_path = image_obj
            elif hasattr(image_obj, 'path'):
                image_path = str(image_obj.path)
            elif hasattr(image_obj, 'name'):
                image_path = str(image_obj.name)
            elif isinstance(image_obj, dict):
                image_path = str(image_obj.get('path', image_obj.get('name', '')))
            elif isinstance(image_obj, (list, tuple)) and len(image_obj) > 0:
                image_path = str(image_obj[0])
            else:
                image_path = str(image_obj)

            image_path = image_path.strip()
            print(f'[handlers] image #{index+1}: path="{image_path}"')

            structured = None

            # ── JSON MODE: find matching JSON by filename stem ────────────────
            if USE_PREPROCESSED_JSON:
                # Pass the full path — json_loader extracts the stem itself.
                # 'shopping-receipt3.jpg' or '/tmp/.../shopping-receipt3.jpg'
                # both produce stem 'shopping-receipt3' inside find_matching_json.
                structured = load_structured_from_json(image_path, JSON_FOLDER, index)
                if structured:
                    stem = os.path.splitext(os.path.basename(image_path))[0]
                    print(f'[handlers] JSON loaded for "{stem}" — skipping OCR')

            # ── PRODUCTION: Cloud Vision OCR via Groq API ───────────────────
            if structured is None:
                if not GROQ_API_KEY:
                    raise ValueError('GROQ_API_KEY is not configured for cloud receipt OCR.')
                structured = parse_receipt_image_with_groq(image_path, GROQ_API_KEY, GROQ_VISION_MODEL)
                print(f'[handlers] Groq Vision ({GROQ_VISION_MODEL}) parsed "{os.path.basename(image_path)}"')

            vendor          = structured['vendor_name']
            date            = structured['date']
            total           = structured['total_amount']
            gst             = structured['gst_amount']
            net             = round(total - gst, 2) if total > gst else total
            vendor_category = structured['vendor_category']

            # Build {item_name: line_total} for charts
            line_cats: dict = {}
            for item in structured.get('line_items', []):
                name = item.get('name', 'Item')
                lt   = item.get('line_total', 0.0)
                if lt > 0:
                    line_cats[name] = round(lt, 2)

            rows.append({
                'id': index + 1,
                'date': date,
                'vendor': vendor,
                'total_amount': total,
                'gst_amount': gst,
                'net_amount': net,
                'category': vendor_category,
                'line_categories': line_cats,
                'confidence': 1.0,
                'debug': f'GROQ_VISION:{GROQ_VISION_MODEL}' if not USE_PREPROCESSED_JSON else 'JSON_MODE',
            })

            # Persist to history (only on success)
            history_mgr.save_entry({
                'uploaded_at': datetime.now().isoformat(),
                'date': date,
                'vendor': vendor,
                'total_amount': total,
                'gst_amount': gst,
                'net_amount': net,
                'category': vendor_category,
                'line_categories': line_cats,
                'confidence': round(float(result['confidence']), 3) if result else 1.0,
            })
            print(f'[handlers] Saved to history: {vendor} Rs.{total:,.0f}')

        except Exception as e:
            import traceback
            err_msg = str(e)
            print(f'[handlers] Error processing image #{index + 1}: {traceback.format_exc()}')
            friendly = 'Rate limited by Groq — please retry' if '429' in err_msg else f'Scan failed: {err_msg[:36]}'
            rows.append({
                'id': index + 1,
                'date': 'Error',
                'vendor': friendly,
                'total_amount': 0,
                'gst_amount': 0,
                'net_amount': 0,
                'category': 'Other',
                'line_categories': {},
                'confidence': 0,
            })
            
    if not rows:
        return "No receipts could be processed. Please try again or check your images.", None, "", pd.DataFrame(), _no_change_dropdown(), state

    receipts_df = pd.DataFrame(rows)

    total_spend = receipts_df['total_amount'].sum()
    total_gst = receipts_df['gst_amount'].sum()
    by_vendor_cat = receipts_df.groupby('category')['total_amount'].sum().sort_values(ascending=False)
    top_vendors = receipts_df.groupby('vendor')['total_amount'].sum().sort_values(ascending=False).head(5)

    # Combine line-item categories across all uploaded receipts for chart
    combined_line_cats: dict = {}
    for row in rows:
        for cat, amt in row.get('line_categories', {}).items():
            combined_line_cats[cat] = combined_line_cats.get(cat, 0) + round(amt, 2)
    combined_line_cats = dict(sorted(combined_line_cats.items(), key=lambda x: -x[1]))

    insights = {
        'total_spending': round(total_spend, 2),
        'total_gst_paid': round(total_gst, 2),
        'receipt_count': len(receipts_df),
        'avg_per_receipt': round(total_spend / len(receipts_df), 2) if len(receipts_df) else 0,
        'by_category': by_vendor_cat.round(2).to_dict(),
        'by_line_category': combined_line_cats,
        'top_vendors': top_vendors.round(2).to_dict(),
    }

    try:
        annual_income = float(str(annual_income_input).replace(',', ''))
    except Exception:
        annual_income = DEFAULT_ANNUAL_INCOME

    state['tax_result'] = compute_tax(annual_income)
    state['deductibles'] = find_deductibles(receipts_df)
    total_deductible = sum(item['deductible_amt'] for item in state['deductibles'].values())
    # Find marginal tax rate: the highest slab the income falls into
    marginal_rate = 0.0
    for upper, lower, rate in FBR_SLABS:
        if annual_income > lower:
            marginal_rate = rate
    tax_saved = round(total_deductible * marginal_rate, 2)

    # Pick the best chart data and accurate label header
    if combined_line_cats:
        chart_data = combined_line_cats
        chart_label_type = 'Item'
    else:
        chart_data = insights['by_category']
        chart_label_type = 'Category'
    top_vendor_cat = by_vendor_cat.index[0] if not by_vendor_cat.empty else 'Other'
    chart_path = make_receipt_chart(chart_data, top_vendor_cat, total_spend, label_type=chart_label_type)

    lines = [
        f"Processed {len(rows)} receipt(s)",
        f"Total Spending  : Rs. {total_spend:,.2f}",
        f"Total GST Paid  : Rs. {total_gst:,.2f}",
        f"Top Category    : {by_vendor_cat.index[0] if not by_vendor_cat.empty else 'N/A'}",
        '',
        '---- FBR Tax Estimate ----',
        f"Annual Income   : Rs. {annual_income:,.0f}",
        f"Annual Tax Due  : Rs. {state['tax_result']['annual_tax']:,.2f}",
        f"Monthly Tax     : Rs. {state['tax_result']['monthly_tax']:,.2f}",
        f"Effective Rate  : {state['tax_result']['effective_rate']}%",
    ]

    if state['deductibles']:
        lines += ['', '-- Deductible Expenses --']
        for cat, item in state['deductibles'].items():
            lines.append(f"{cat}: Rs. {item['deductible_amt']:,.2f} deductible")
        lines.append(f"Estimated Tax Saved: Rs. {tax_saved:,.2f}")

    if combined_line_cats:
        lines += ['', '-- Product Breakdown (this receipt) --']
        for cat, amt in list(combined_line_cats.items())[:5]:
            lines.append(f"  {cat}: Rs. {amt:,.2f}")

    summary = '\n'.join(lines)
    display_df = receipts_df[['id', 'date', 'vendor', 'total_amount', 'gst_amount', 'category', 'confidence']]

    # Return updated dropdown choices as well
    new_choices = history_mgr.dropdown_choices()
    return summary, chart_path, '', display_df, _update_dropdown(new_choices), state

# ── History viewer ────────────────────────────────────────────────────────────

def view_history(selection: str, request=None, country_code: str = DEFAULT_COUNTRY_CODE):
    """Called when the user selects a period or receipt in the history dropdown."""
    session_id = request.session_hash if request else 'default'
    history_mgr = get_history_manager(session_id, country_code=country_code)
    country = get_country(country_code)

    if not selection or selection == 'No history yet':
        return f"No {country['name']} receipts recorded yet. Add or scan receipts from the Dashboard to build your history.", None, ''

    entries = history_mgr.filter_entries(selection)
    if not entries:
        return 'No records found for this period.', None, ''

    agg = history_mgr.aggregate(entries)
    chart_path = make_history_chart(
        agg,
        currency_symbol=country['currency_symbol'],
        currency_code=country['currency_code'],
    )
    summary = _history_summary(agg, selection, country)
    return summary, chart_path, _history_table(entries, country)


def delete_history_entry(selection: str, request=None, country_code: str = DEFAULT_COUNTRY_CODE):
    """
    Delete the currently selected individual receipt from history.
    Year / Month / All Time selections are protected — cannot be deleted.
    """
    protected = {'All Time', 'No history yet', ''}
    session_id = request.session_hash if request else 'default'
    history_mgr = get_history_manager(session_id, country_code=country_code)
    
    if (not selection
            or selection in protected
            or selection.startswith('Year:')
            or selection.startswith('Month:')):
        new_choices = history_mgr.dropdown_choices()
        return (
            _gr_update(choices=new_choices, value=new_choices[0] if new_choices else None),
            _gr_update(), _gr_update(), _gr_update(),
            'Select a specific receipt entry to delete (not a Year/Month filter).',
        )

    # Find and remove the matching entry from history atomically
    if not history_mgr.delete_by_label(selection):
        new_choices = history_mgr.dropdown_choices()
        return (
            _gr_update(choices=new_choices, value=new_choices[0] if new_choices else None),
            _gr_update(), _gr_update(), _gr_update(),
            'Entry not found.',
        )

    new_choices = history_mgr.dropdown_choices()
    new_val = new_choices[0] if new_choices else None
    return (
        _gr_update(choices=new_choices, value=new_val),
        '',        # clear summary
        None,      # clear chart
        '',        # clear table
        f'Deleted: {selection}',
    )


def _history_table(entries: list, country: dict | None = None) -> str:
    """Format entries as a plain-text table for the history textbox."""
    if not entries:
        return ''
    sym = country['currency_symbol'] if country else 'Rs. '
    lines = ['Date        Vendor                    Total       Category',
             '-' * 66]
    for e in reversed(entries):
        date = e.get('date', e.get('uploaded_at', '')[:10])
        vendor = e.get('vendor', 'Unknown')[:25]
        total = e.get('total_amount', 0)
        cat = e.get('category', 'Other')
        lines.append(f"{date:<12}{vendor:<26}{sym}{total:>9,.0f}  {cat}")
    lines.append('-' * 66)
    lines.append(f"{'Total receipts:':>38} {len(entries)}")
    return '\n'.join(lines)


def _history_summary(agg: dict, selection: str, country: dict | None = None) -> str:
    if not agg:
        return 'No data available.'
    country = country or get_country(DEFAULT_COUNTRY_CODE)
    sym = country['currency_symbol']
    tax_lbl = country['sales_tax_label']

    lines = [
        f"Region             : {country['name']} ({country['authority']})",
        f"Period             : {selection}",
        f"Receipts Processed : {agg['receipt_count']}",
        f"Total Spending     : {sym}{agg['total_spending']:,.2f}",
        f"Total {tax_lbl:<12} : {sym}{agg['total_gst']:,.2f}",
        f"Avg per Receipt    : {sym}{agg['avg_per_receipt']:,.2f}",
        '',
        '---- Category Breakdown ----',
    ]
    for cat, amt in agg['by_category'].items():
        pct = round(amt / agg['total_spending'] * 100, 1) if agg['total_spending'] else 0
        lines.append(f"  {cat:<25} {sym}{amt:>10,.2f}  ({pct}%)")

    if agg.get('by_line_category'):
        lines += ['', '---- Product-Level Breakdown ----']
        for cat, amt in list(agg['by_line_category'].items())[:8]:
            lines.append(f"  {cat:<25} {sym}{amt:>10,.2f}")

    lines += ['', '---- Top Vendors ----']
    for vendor, amt in agg['top_vendors'].items():
        lines.append(f"  {vendor:<25} {sym}{amt:>10,.2f}")

    lines += [
        '',
        '---- Conclusion ----',
        f"Highest spend category : {agg['top_category']}",
    ]
    if agg.get('top_line_category'):
        lines.append(f"Most bought product type : {agg['top_line_category']}")

    top_cat = agg['top_category']
    advice_map = {
        'Food & Dining': 'Consider cooking at home more to cut dining costs.',
        'Groceries': 'Buy staples in bulk to reduce grocery spend.',
        'Transport': 'Carpooling or public transport can significantly cut fuel costs.',
        'Medical': f"Medical expenses may qualify for tax relief under {country['authority']} rules.",
        'Utilities': 'Energy-saving appliances can lower utility bills over time.',
        'Education': f"Keep official receipts — education costs may qualify for {country['authority']} credits or deductions.",
        'Entertainment': 'Set a monthly entertainment budget to stay on track.',
    }
    if top_cat in advice_map:
        lines += ['', f"Tip: {advice_map[top_cat]}"]

    return '\n'.join(lines)


# ── Dropdown helpers ──────────────────────────────────────────────────────────

def _update_dropdown(choices: list):
    return _gr_update(choices=choices, value=choices[0] if choices else None)


def _no_change_dropdown():
    return _gr_update()


def get_initial_dropdown_choices() -> list:
    """Returns initial dropdown for the UI; uses the default shared history file."""
    return get_history_manager('default').dropdown_choices()


# ── Chat ──────────────────────────────────────────────────────────────────────

def chat_fn(user_message, history, state: dict, request=None, country_code: str = DEFAULT_COUNTRY_CODE):
    groq_api_key = GROQ_API_KEY
    if not groq_api_key or groq_api_key.strip() == '':
        history = history or []
        history.append({'role': 'user', 'content': user_message})
        history.append({'role': 'assistant', 'content': 'Please configure the Groq API key in the backend.'})
        return history, ''

    country = get_country(country_code)
    sym = country['currency_symbol']
    curr = country['currency_code']
    tax_lbl = country['sales_tax_label']

    session_id = request.session_hash if request else 'default'
    history_mgr = get_history_manager(session_id, country_code=country_code)
    all_entries = history_mgr.all_entries()
    agg = history_mgr.aggregate(all_entries)

    context = ''
    if agg:
        context = f"""
=== USER EXPENSE DATA (ALL TIME HISTORY) ===
Total Spending: {sym}{agg.get('total_spending', 0):,.2f} ({curr})
Total {tax_lbl} Paid: {sym}{agg.get('total_gst', 0):,.2f}
Receipts Processed: {agg.get('receipt_count', 0)}
Category Breakdown: {json.dumps(agg.get('by_category', {}), indent=2)}
Top Vendors: {json.dumps(agg.get('top_vendors', {}), indent=2)}
"""
    if state and state.get('tax_result'):
        context += f"""
Annual Income: {sym}{state['tax_result'].get('annual_income', 0):,.0f}
Annual Tax Due: {sym}{state['tax_result'].get('annual_tax', 0):,.2f}
Effective Tax Rate: {state['tax_result'].get('effective_rate', 0)}%
"""
    if state and state.get('deductibles'):
        context += f"Deductible Expenses: {json.dumps(state['deductibles'], indent=2)}"

    slabs_lines = []
    if country.get('standard_deduction', 0) > 0:
        slabs_lines.append(f"Standard Personal Allowance / Deduction: {sym}{country['standard_deduction']:,.0f}")
    for upper, lower, rate in country['slabs']:
        hi = f"{sym}{upper:,.0f}" if upper != float('inf') else 'above'
        slabs_lines.append(f"{sym}{lower:,.0f} to {hi}: {rate * 100:.2f}%")
    slabs_text = '\n'.join(slabs_lines)
    notes_text = '\n'.join(f"- {n}" for n in country.get('notes', []))

    system_prompt = f"""You are TaxMate AI, a financial advisor and personal tax specialist for {country['name']}.
You follow {country['authority_full']} ({country['authority']}) personal income tax rules for Tax Year {country['tax_year']}, {country['name']} {tax_lbl} rules (standard rate: {country['standard_vat']}), and personal finance best practices.

Here are the configured {country['authority']} income tax slabs ({curr}) for {country['tax_year']}:
{slabs_text}

Key local rules:
{notes_text}

Always respond in the same language as the user (e.g., {country['languages']}).
Be specific and use exact {curr} ({sym}) amounts from the data.
Keep responses concise (max 160 words) unless detail is requested.
Never make up numbers — only use what is in the context or the slabs provided above.

{context if context else f'No expense data loaded yet. Answer general {country["name"]} ({country["authority"]}) tax questions using the slabs provided above.'}"""

    try:
        client = Groq(api_key=groq_api_key.strip())
        messages = [{'role': 'system', 'content': system_prompt}]
        for msg in (history or []):
            messages.append({'role': msg.get('role', ''), 'content': msg.get('content', '')})
        messages.append({'role': 'user', 'content': user_message})

        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=messages,
            max_tokens=512,
            temperature=0.3,
        )
        reply = response.choices[0].message.content
    except Exception as error:
        reply = f'Groq error: {error}'

    history = history or []
    history.append({'role': 'user', 'content': user_message})
    history.append({'role': 'assistant', 'content': reply})
    return history, ''


# ── Global Quick Tax Calculator ───────────────────────────────────────────────

def quick_tax(
    income,
    country_code: str = DEFAULT_COUNTRY_CODE,
    filing_status: str = 'single',
    worker_type: str = 'salaried',
    local_tax_pct: float = 0.0,
):
    country = get_country(country_code)
    result = compute_tax(
        income,
        country_code,
        filing_status=filing_status,
        worker_type=worker_type,
        local_tax_pct=local_tax_pct,
    )
    sym = country['currency_symbol']
    lines = [
        f"Country        : {country['name']} ({country['authority']} · {country['tax_year']})",
        f"Profile        : {result['filing_status'].title()} · {result['worker_type'].replace('_', ' ').title()}",
        f"Annual Income  : {sym}{result['annual_income']:>14,.2f}",
    ]
    if result['standard_deduction'] > 0:
        lines.append(f"Std. Allowance : {sym}{result['standard_deduction']:>14,.2f}")
        lines.append(f"Taxable Income : {sym}{result['taxable_income']:>14,.2f}")
    lines += [
        f"Annual Tax     : {sym}{result['annual_tax']:>14,.2f}",
        f"Monthly Tax    : {sym}{result['monthly_tax']:>14,.2f}",
        f"Effective Rate : {result['effective_rate']}%",
        '',
        '-- Bracket Breakdown --',
    ]
    for slab in result['slab_breakdown']:
        lines.append(f"  {slab['slab']:<34} @ {slab['rate']:<6} -> {sym}{slab['tax']:>11,.2f}")
    lines += [
        '',
        f"-- {country['authority']} Notes ({country['sales_tax_label']}: {country['standard_vat']} · Verified: {country.get('last_verified', '2026-11-29')}) --",
        f"* {country.get('accuracy_note', 'Estimate only — not formal tax advice.')}",
    ]
    if result['worker_type'] == 'self_employed':
        lines.append(f"* Self-employed / freelancer: includes estimated {country.get('se_label', 'self-employment contribution')}.")
    for note in country.get('notes', []):
        lines.append(f'* {note}')
    lines.append(f"* Filing deadline: {country['filing_deadline']}")
    lines.append('* Disclaimer: Estimates are for planning only and do not constitute legal or certified tax advice.')
    return '\n'.join(lines)
