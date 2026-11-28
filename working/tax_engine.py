import pandas as pd

from .countries import DEFAULT_COUNTRY_CODE, get_country

# Countries where married joint filing commonly doubles standard allowance / bracket thresholds
_JOINT_SPLITTING_COUNTRIES = {'US', 'DE', 'FR', 'IE', 'CH', 'ES', 'PT', 'BE'}


def _fmt_bound(val: float, sym: str) -> str:
    if val >= 1_000_000:
        return f'{sym}{val / 1e6:.2f}M'.rstrip('0').rstrip('.')
    if val >= 1_000:
        return f'{sym}{val / 1e3:.1f}K'.rstrip('0').rstrip('.')
    return f'{sym}{val:,.0f}'


def compute_tax(
    income: float,
    country_code: str = DEFAULT_COUNTRY_CODE,
    filing_status: str = 'single',
    worker_type: str = 'salaried',
    local_tax_pct: float = 0.0,
) -> dict:
    country = get_country(country_code)
    sym = country['currency_symbol']
    income = max(0.0, float(income or 0.0))
    filing_status = 'married' if str(filing_status).lower() == 'married' else 'single'
    worker_type = 'self_employed' if str(worker_type).lower() == 'self_employed' else 'salaried'
    local_tax_pct = max(0.0, min(25.0, float(local_tax_pct or 0.0)))

    # Married joint-filing multiplier for countries with joint splitting
    joint_mult = 2.0 if (filing_status == 'married' and country['code'] in _JOINT_SPLITTING_COUNTRIES) else 1.0

    std_ded = float(country.get('standard_deduction', 0.0) or 0.0) * joint_mult
    taxable = max(0.0, income - std_ded)

    tax = 0.0
    marginal_rate = 0.0
    breakdown = []

    if std_ded > 0:
        exempt_used = min(income, std_ded)
        breakdown.append({
            'slab': f'Standard Allowance (up to {_fmt_bound(std_ded, sym)})',
            'rate': '0.0%',
            'tax': 0.0,
            'chunk': round(exempt_used, 2),
        })

    # Self-employed / non-salaried small surcharge adjustment only if country has income tax
    has_pit = any(rate > 0 for _, _, rate in country['slabs'])
    for upper, lower, rate in country['slabs']:
        scaled_lower = lower * joint_mult
        scaled_upper = upper * joint_mult if upper != float('inf') else float('inf')
        if taxable <= scaled_lower:
            break
        chunk = min(taxable, scaled_upper) - scaled_lower
        tax_here = chunk * rate
        tax += tax_here
        marginal_rate = rate
        if scaled_upper != float('inf'):
            label = f'{_fmt_bound(scaled_lower, sym)} – {_fmt_bound(scaled_upper, sym)}'
        else:
            label = f'Above {_fmt_bound(scaled_lower, sym)}'
        breakdown.append({
            'slab': label,
            'rate': f'{rate * 100:.1f}%',
            'tax': round(tax_here, 2),
        })
        if taxable <= scaled_upper:
            break

    # Self-employment / freelancer social contribution or business differential
    se_tax = 0.0
    if worker_type == 'self_employed' and taxable > 0:
        se_rate = float(country.get('se_rate', 0.0) or 0.0)
        se_base = taxable * float(country.get('se_base_factor', 1.0) or 1.0)
        if se_rate > 0:
            # For India's 4% cess, apply to income tax; otherwise apply to self-employment base
            if country['code'] == 'IN':
                se_tax = round(tax * se_rate, 2)
            else:
                se_tax = round(se_base * se_rate, 2)
            tax += se_tax
            breakdown.append({
                'slab': country.get('se_label', 'Self-Employment Contribution'),
                'rate': f'{se_rate * 100:.1f}%',
                'tax': se_tax,
            })

    # Optional State / Provincial / Municipal tax
    local_tax = 0.0
    if local_tax_pct > 0 and taxable > 0:
        local_tax = round(taxable * (local_tax_pct / 100.0), 2)
        tax += local_tax
        breakdown.append({
            'slab': 'State / Provincial / Local Tax',
            'rate': f'{local_tax_pct:.1f}%',
            'tax': local_tax,
        })

    return {
        'country_code': country['code'],
        'country_name': country['name'],
        'authority': country['authority'],
        'currency_code': country['currency_code'],
        'currency_symbol': sym,
        'tax_year': country['tax_year'],
        'last_verified': country.get('last_verified', ''),
        'accuracy_note': country.get('accuracy_note', ''),
        'filing_status': filing_status,
        'worker_type': worker_type,
        'self_employment_tax': se_tax,
        'local_tax_pct': local_tax_pct,
        'local_tax': local_tax,
        'has_pit': has_pit,
        'annual_income': round(income, 2),
        'standard_deduction': round(std_ded, 2),
        'taxable_income': round(taxable, 2),
        'annual_tax': round(tax, 2),
        'monthly_tax': round(tax / 12, 2),
        'effective_rate': round(tax / income * 100, 2) if income else 0.0,
        'marginal_rate': round((marginal_rate * 100) + local_tax_pct, 2),
        'slab_breakdown': breakdown,
    }


def find_deductibles(df: pd.DataFrame, country_code: str = DEFAULT_COUNTRY_CODE) -> dict:
    country = get_country(country_code)
    result = {}
    if df is None or df.empty:
        return result
    for category, factor in country.get('deductibles', {}).items():
        if factor == 0:
            continue
        subset = df[df['category'] == category]
        if not subset.empty:
            total = float(subset['total_amount'].sum())
            result[category] = {
                'total_spent': round(total, 2),
                'deductible_amt': round(total * factor, 2),
                'deductible_pct': f'{factor * 100:.0f}%',
            }
    return result
