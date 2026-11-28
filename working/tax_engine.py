import pandas as pd

from .config import DEDUCTIBLE_CATEGORIES, FBR_SLABS


def compute_tax(income: float) -> dict:
    tax = 0.0
    breakdown = []

    for upper, lower, rate in FBR_SLABS:
        if income <= lower:
            break
        chunk = min(income, upper) - lower
        tax_here = chunk * rate
        tax += tax_here
        label = f'Up to Rs.{upper/1e6:.1f}M' if upper != float('inf') else f'Rs.{lower/1e6:.1f}M+'
        breakdown.append({'slab': label, 'rate': f'{rate * 100:.1f}%', 'tax': round(tax_here, 2)})
        if income <= upper:
            break

    return {
        'annual_income': round(income, 2),
        'annual_tax': round(tax, 2),
        'monthly_tax': round(tax / 12, 2),
        'effective_rate': round(tax / income * 100, 2) if income else 0,
        'slab_breakdown': breakdown,
    }


def find_deductibles(df: pd.DataFrame) -> dict:
    result = {}
    for category, factor in DEDUCTIBLE_CATEGORIES.items():
        if factor == 0:
            continue

        subset = df[df['category'] == category]
        if not subset.empty:
            total = subset['total_amount'].sum()
            result[category] = {
                'total_spent': round(total, 2),
                'deductible_amt': round(total * factor, 2),
                'deductible_pct': f'{factor * 100:.0f}%',
            }
    return result

