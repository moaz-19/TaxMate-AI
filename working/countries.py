"""
Global 50-Country Tax Registry for TaxMate AI (2025/2026 National/Federal Rates).

Each country defines:
  - Tax authority name, currency code/symbol, VAT/GST label & standard rate
  - Filing deadline, default salary & interactive slider bounds
  - Standard deduction (applied before slabs when applicable) + progressive slabs
  - Deductible expense categories & country-specific notes
"""

from __future__ import annotations

INF = float('inf')


def _c(
    code: str,
    name: str,
    region: str,
    authority: str,
    authority_full: str,
    currency_code: str,
    currency_symbol: str,
    sales_tax_label: str,
    standard_vat: str,
    tax_year: str,
    filing_deadline: str,
    default_income: int,
    slider_min: int,
    slider_max: int,
    slider_step: int,
    slabs: list[tuple[float, float, float]],
    standard_deduction: float = 0.0,
    deductibles: dict[str, float] | None = None,
    notes: list[str] | None = None,
    languages: str = 'English',
) -> dict:
    return {
        'code': code,
        'name': name,
        'region': region,
        'authority': authority,
        'authority_full': authority_full,
        'currency_code': currency_code,
        'currency_symbol': currency_symbol,
        'sales_tax_label': sales_tax_label,
        'standard_vat': standard_vat,
        'tax_year': tax_year,
        'filing_deadline': filing_deadline,
        'default_income': default_income,
        'slider_min': slider_min,
        'slider_max': slider_max,
        'slider_step': slider_step,
        'standard_deduction': standard_deduction,
        'slabs': slabs,
        'deductibles': deductibles if deductibles is not None else {
            'Medical': 0.10,
            'Education': 0.50,
            'Zakat & Donation': 1.0,
        },
        'notes': notes or [],
        'languages': languages,
    }


COUNTRIES: dict[str, dict] = {
    # ── AMERICAS (8) ──────────────────────────────────────────────────────────
    'US': _c(
        'US', 'United States', 'Americas', 'IRS', 'Internal Revenue Service',
        'USD', '$', 'Sales Tax', '0%–10% (state)', '2026', 'April 15',
        85_000, 15_000, 500_000, 5_000,
        [(11_925, 0, 0.10), (50_400, 11_925, 0.12), (105_700, 50_400, 0.22),
         (201_775, 105_700, 0.24), (256_050, 201_775, 0.32), (640_600, 256_050, 0.35), (INF, 640_600, 0.37)],
        standard_deduction=16_100,
        deductibles={'Medical': 0.15, 'Education': 0.25, 'Zakat & Donation': 1.0},
        notes=[
            'Federal Single-filer brackets with $16,100 standard deduction (2026).',
            'State & local income taxes and FICA (Social Security/Medicare) are additional.',
            'Qualified charitable donations & medical expenses above 7.5% AGI may be itemized.',
            'Federal filing deadline: April 15.',
        ],
    ),
    'CA': _c(
        'CA', 'Canada', 'Americas', 'CRA', 'Canada Revenue Agency',
        'CAD', 'C$', 'GST/HST', '5%–15%', '2026', 'April 30',
        85_000, 15_000, 400_000, 5_000,
        [(58_523, 0, 0.14), (117_045, 58_523, 0.205), (181_440, 117_045, 0.26),
         (258_482, 181_440, 0.29), (INF, 258_482, 0.33)],
        standard_deduction=16_129,
        notes=[
            '2026 Federal income tax brackets (Basic Personal Amount ~C$16,129).',
            'Provincial/territorial income tax, CPP, and EI apply in addition to federal tax.',
            'Eligible medical expenses, tuition credits, and registered charity donations reduce tax.',
            'Individual filing deadline: April 30.',
        ],
        languages='English or French',
    ),
    'MX': _c(
        'MX', 'Mexico', 'Americas', 'SAT', 'Servicio de Administración Tributaria',
        'MXN', 'MX$', 'IVA', '16%', '2026', 'April 30',
        420_000, 60_000, 5_500_000, 20_000,
        [(8_952, 0, 0.0192), (75_984, 8_952, 0.064), (133_536, 75_984, 0.1088),
         (155_229, 133_536, 0.16), (185_852, 155_229, 0.1792), (374_837, 185_852, 0.2136),
         (590_795, 374_837, 0.2352), (1_127_926, 590_795, 0.30), (1_503_902, 1_127_926, 0.32),
         (4_511_707, 1_503_902, 0.34), (INF, 4_511_707, 0.35)],
        notes=[
            'Federal ISR progressive scale (1.92%–35%).',
            'Personal deductions include medical/dental bills, tuition, and authorized donations (with CFDI invoice).',
            'Standard VAT (IVA) is 16%. Annual return deadline: April 30.',
        ],
        languages='Spanish or English',
    ),
    'BR': _c(
        'BR', 'Brazil', 'Americas', 'Receita Federal', 'Receita Federal do Brasil',
        'BRL', 'R$', 'ICMS/IBS', '17%–22%', '2026', 'May 31',
        96_000, 24_000, 600_000, 6_000,
        [(60_000, 0, 0.00), (75_000, 60_000, 0.15), (90_000, 75_000, 0.225), (INF, 90_000, 0.275)],
        notes=[
            'Reflects 2026 IRPF exemption up to R$5,000/month (R$60,000/year) scaling to 27.5% top rate.',
            'Medical expenses and qualifying education costs are deductible under the complete return.',
            'INSS social security contributions are separate. Annual DIRPF deadline: May 31.',
        ],
        languages='Portuguese or English',
    ),
    'AR': _c(
        'AR', 'Argentina', 'Americas', 'ARCA', 'Agencia de Recaudación y Control Aduanero',
        'ARS', 'ARS ', 'IVA', '21%', '2026', 'June 30',
        30_000_000, 6_000_000, 150_000_000, 2_000_000,
        [(18_000_000, 0, 0.00), (24_000_000, 18_000_000, 0.05), (36_000_000, 24_000_000, 0.12),
         (52_000_000, 36_000_000, 0.19), (75_000_000, 52_000_000, 0.27), (120_000_000, 75_000_000, 0.31),
         (INF, 120_000_000, 0.35)],
        notes=[
            'Impuesto a las Ganancias scales 5%–35%; thresholds are CPI-indexed semi-annually.',
            'Standard VAT (IVA) is 21%.',
            'Allowable deductions include private healthcare, education, and domestic help (subject to caps).',
        ],
        languages='Spanish or English',
    ),
    'CL': _c(
        'CL', 'Chile', 'Americas', 'SII', 'Servicio de Impuestos Internos',
        'CLP', 'CLP ', 'IVA', '19%', '2026', 'April 30',
        24_000_000, 6_000_000, 250_000_000, 2_000_000,
        [(11_260_000, 0, 0.00), (25_020_000, 11_260_000, 0.04), (41_700_000, 25_020_000, 0.08),
         (58_380_000, 41_700_000, 0.135), (75_060_000, 58_380_000, 0.23), (100_080_000, 75_060_000, 0.304),
         (201_500_000, 100_080_000, 0.35), (INF, 201_500_000, 0.40)],
        notes=[
            'Impuesto Global Complementario (IGC) based on UTA brackets (exempt up to 13.5 UTA).',
            'Standard VAT (IVA) is 19%. Operación Renta filing deadline: April 30.',
        ],
        languages='Spanish or English',
    ),
    'CO': _c(
        'CO', 'Colombia', 'Americas', 'DIAN', 'Dirección de Impuestos y Aduanas Nacionales',
        'COP', 'COP ', 'IVA', '19%', '2026', 'August–October',
        90_000_000, 20_000_000, 1_200_000_000, 10_000_000,
        [(57_087_660, 0, 0.00), (89_035_800, 57_087_660, 0.19), (214_733_400, 89_035_800, 0.28),
         (454_082_580, 214_733_400, 0.33), (993_534_780, 454_082_580, 0.35), (INF, 993_534_780, 0.39)],
        notes=[
            '2026 UVT-based brackets (1 UVT = COP 52,374; first 1,090 UVT exempt).',
            'Standard VAT (IVA) is 19%. Filing window runs August–October by NIT last digits.',
        ],
        languages='Spanish or English',
    ),
    'PE': _c(
        'PE', 'Peru', 'Americas', 'SUNAT', 'Superintendencia Nacional de Aduanas y de Administración Tributaria',
        'PEN', 'S/ ', 'IGV', '18%', '2026', 'March–April',
        72_000, 20_000, 400_000, 5_000,
        [(27_500, 0, 0.08), (110_000, 27_500, 0.14), (192_500, 110_000, 0.17),
         (247_500, 192_500, 0.20), (INF, 247_500, 0.30)],
        standard_deduction=38_500,
        notes=[
            '2026 UIT-based brackets (1 UIT = S/ 5,500; first 7 UIT / S/ 38,500 exempt).',
            'Up to 3 extra UIT deductible for qualifying healthcare, rent, and restaurant receipts.',
            'Standard VAT (IGV) is 18%.',
        ],
        languages='Spanish or English',
    ),

    # ── EUROPE (15) ───────────────────────────────────────────────────────────
    'GB': _c(
        'GB', 'United Kingdom', 'Europe', 'HMRC', 'HM Revenue & Customs',
        'GBP', '£', 'VAT', '20%', '2026/27', 'January 31',
        55_000, 12_000, 250_000, 2_500,
        [(12_570, 0, 0.00), (50_270, 12_570, 0.20), (125_140, 50_270, 0.40), (INF, 125_140, 0.45)],
        notes=[
            'England, Wales & NI bands (Scotland uses separate 19%–48% bands).',
            'Personal Allowance (£12,570) tapers by £1 for every £2 earned over £100,000.',
            'National Insurance contributions apply separately. Self Assessment deadline: Jan 31.',
        ],
    ),
    'DE': _c(
        'DE', 'Germany', 'Europe', 'Finanzamt', 'Bundeszentralamt für Steuern / Finanzamt',
        'EUR', '€', 'MwSt (VAT)', '19%', '2026', 'July 31',
        65_000, 12_000, 350_000, 2_500,
        [(12_348, 0, 0.00), (17_443, 12_348, 0.18), (69_879, 17_443, 0.32),
         (277_826, 69_879, 0.42), (INF, 277_826, 0.45)],
        notes=[
            '2026 Grundfreibetrag (tax-free allowance) is €12,348 (single filer).',
            'Approximates Germany’s smooth progressive formula (14%–42% zone, 45% Reichensteuer).',
            'Solidarity surcharge, church tax (if applicable), and social security are separate.',
            'Standard VAT (MwSt) is 19%. Filing deadline: July 31.',
        ],
        languages='German or English',
    ),
    'FR': _c(
        'FR', 'France', 'Europe', 'DGFiP', 'Direction Générale des Finances Publiques',
        'EUR', '€', 'TVA (VAT)', '20%', '2026', 'May–June',
        55_000, 12_000, 250_000, 2_500,
        [(11_600, 0, 0.00), (29_579, 11_600, 0.11), (84_577, 29_579, 0.30),
         (181_917, 84_577, 0.41), (INF, 181_917, 0.45)],
        notes=[
            '2026 single-share (1 part) progressive brackets; households split via quotient familial.',
            'Social charges (CSG/CRDS) apply separately. Standard VAT (TVA) is 20%.',
            'Charitable donations qualify for 66%–75% tax credit up to statutory caps.',
        ],
        languages='French or English',
    ),
    'IT': _c(
        'IT', 'Italy', 'Europe', 'Agenzia delle Entrate', 'Agenzia delle Entrate',
        'EUR', '€', 'IVA (VAT)', '22%', '2026', 'September 30',
        45_000, 10_000, 200_000, 2_000,
        [(28_000, 0, 0.23), (50_000, 28_000, 0.33), (INF, 50_000, 0.43)],
        notes=[
            '2026 IRPEF national brackets (middle band reduced from 35% to 33%).',
            'Regional (1.23%–3.33%) and municipal surcharges apply on top.',
            '19% tax credit available on qualifying medical & education expenses. Standard IVA: 22%.',
        ],
        languages='Italian or English',
    ),
    'ES': _c(
        'ES', 'Spain', 'Europe', 'AEAT', 'Agencia Estatal de Administración Tributaria',
        'EUR', '€', 'IVA (VAT)', '21%', '2026', 'June 30',
        45_000, 12_000, 350_000, 2_500,
        [(12_450, 0, 0.19), (20_200, 12_450, 0.24), (35_200, 20_200, 0.30),
         (60_000, 35_200, 0.37), (300_000, 60_000, 0.45), (INF, 300_000, 0.47)],
        notes=[
            'Combined state + typical regional IRPF general scale (19%–47%; varies by Autonomous Community).',
            'Personal minimum allowance (~€5,550) reduces effective tax. Standard IVA: 21%.',
            'Declaración de la Renta deadline: June 30.',
        ],
        languages='Spanish or English',
    ),
    'NL': _c(
        'NL', 'Netherlands', 'Europe', 'Belastingdienst', 'Belastingdienst',
        'EUR', '€', 'BTW (VAT)', '21%', '2026', 'May 1',
        60_000, 15_000, 200_000, 2_500,
        [(38_883, 0, 0.3575), (78_426, 38_883, 0.3756), (INF, 78_426, 0.495)],
        notes=[
            '2026 Box 1 employment brackets (includes national insurance in Bracket 1).',
            'General & labour tax credits (Algemene heffingskorting / Arbeidskorting) significantly lower net tax.',
            'Standard VAT (BTW) is 21%. Annual return deadline: May 1.',
        ],
        languages='Dutch or English',
    ),
    'CH': _c(
        'CH', 'Switzerland', 'Europe', 'FTA / ESTV', 'Swiss Federal Tax Administration',
        'CHF', 'CHF ', 'MWST (VAT)', '8.1%', '2026', 'March 31',
        110_000, 25_000, 500_000, 5_000,
        [(17_800, 0, 0.00), (31_600, 17_800, 0.0077), (41_400, 31_600, 0.0088),
         (55_200, 41_400, 0.0264), (72_500, 55_200, 0.0297), (103_600, 72_500, 0.066),
         (176_000, 103_600, 0.088), (793_900, 176_000, 0.11), (INF, 793_900, 0.115)],
        notes=[
            'Direct Federal Tax brackets (max 11.5% single).',
            'Cantonal & municipal taxes apply additionally (combined top rate typically 22%–42% by canton).',
            'Standard VAT is 8.1%. Pillar 3a and medical costs above 5% net income are deductible.',
        ],
        languages='German, French, Italian, or English',
    ),
    'SE': _c(
        'SE', 'Sweden', 'Europe', 'Skatteverket', 'Swedish Tax Agency (Skatteverket)',
        'SEK', 'SEK ', 'Moms (VAT)', '25%', '2026', 'May 2',
        540_000, 150_000, 1_500_000, 20_000,
        [(643_000, 0, 0.32), (INF, 643_000, 0.52)],
        notes=[
            'Average municipal tax (~32%) up to SEK 643,000, plus 20% national state tax above (2026).',
            'Jobbskatteavdrag (earned income credit) lowers effective tax for salaried workers.',
            'Standard VAT (Moms) is 25%. Filing deadline: May 2.',
        ],
        languages='Swedish or English',
    ),
    'NO': _c(
        'NO', 'Norway', 'Europe', 'Skatteetaten', 'Norwegian Tax Administration',
        'NOK', 'NOK ', 'MVA (VAT)', '25%', '2026', 'April 30',
        700_000, 200_000, 2_000_000, 25_000,
        [(226_100, 0, 0.296), (318_300, 226_100, 0.313), (725_050, 318_300, 0.336),
         (980_100, 725_050, 0.433), (1_467_200, 980_100, 0.464), (INF, 1_467_200, 0.474)],
        standard_deduction=108_550,
        notes=[
            'Combines 22% ordinary tax + 7.6% employee NIC + 2026 Trinnskatt (1.7%–17.8%).',
            'Personal allowance (~NOK 108,550) applied. Standard VAT (MVA): 25%.',
            'Annual tax return deadline: April 30.',
        ],
        languages='Norwegian or English',
    ),
    'DK': _c(
        'DK', 'Denmark', 'Europe', 'Skattestyrelsen', 'Danish Tax Agency (Skattestyrelsen)',
        'DKK', 'DKK ', 'Moms (VAT)', '25%', '2026', 'May 1',
        580_000, 150_000, 3_000_000, 25_000,
        [(51_600, 0, 0.08), (641_200, 51_600, 0.42), (777_900, 641_200, 0.49),
         (2_592_700, 777_900, 0.56), (INF, 2_592_700, 0.605)],
        notes=[
            '2026 reformed structure: 8% AM-bidrag + ~25% municipal + 12.01% bottom + 7.5% middle/top + 5% top-top.',
            'Personal allowance (~DKK 51,600) and employment deductions reduce effective tax.',
            'Standard VAT (Moms) is 25%.',
        ],
        languages='Danish or English',
    ),
    'IE': _c(
        'IE', 'Ireland', 'Europe', 'Revenue', 'Office of the Revenue Commissioners',
        'EUR', '€', 'VAT', '23%', '2026', 'October 31',
        55_000, 15_000, 200_000, 2_500,
        [(44_000, 0, 0.20), (INF, 44_000, 0.40)],
        notes=[
            '2026 Single standard rate cut-off: €44,000 at 20%, balance at 40%.',
            'Personal & Employee Tax Credits (€4,000 total) directly reduce tax due; USC & PRSI apply separately.',
            'Standard VAT is 23%. Qualifying health expenses earn 20% relief.',
        ],
    ),
    'BE': _c(
        'BE', 'Belgium', 'Europe', 'SPF Finances', 'Federal Public Service Finance',
        'EUR', '€', 'BTW/TVA', '21%', '2026', 'June 30',
        52_000, 15_000, 180_000, 2_500,
        [(16_720, 0, 0.25), (29_510, 16_720, 0.40), (51_070, 29_510, 0.45), (INF, 51_070, 0.50)],
        standard_deduction=11_550,
        notes=[
            '2026 progressive federal brackets (25%–50%) with €11,550 basic tax-free allowance.',
            'Municipal surtaxes (0%–9%) apply on top of federal tax. Standard VAT is 21%.',
        ],
        languages='Dutch, French, or English',
    ),
    'AT': _c(
        'AT', 'Austria', 'Europe', 'BMF', 'Federal Ministry of Finance (Finanzamt Österreich)',
        'EUR', '€', 'USt (VAT)', '20%', '2026', 'June 30',
        55_000, 15_000, 250_000, 2_500,
        [(13_539, 0, 0.00), (21_992, 13_539, 0.20), (36_458, 21_992, 0.30),
         (70_365, 36_458, 0.40), (104_859, 70_365, 0.48), (1_000_000, 104_859, 0.50), (INF, 1_000_000, 0.55)],
        notes=[
            '2026 inflation-adjusted Einkommensteuer brackets (€13,539 tax-free threshold).',
            '13th & 14th salary payments receive preferential 6% taxation up to statutory limits.',
            'Standard VAT (USt) is 20%.',
        ],
        languages='German or English',
    ),
    'PL': _c(
        'PL', 'Poland', 'Europe', 'KAS', 'National Revenue Administration (KAS)',
        'PLN', 'PLN ', 'VAT', '23%', '2026', 'April 30',
        120_000, 30_000, 500_000, 5_000,
        [(30_000, 0, 0.00), (120_000, 30_000, 0.12), (1_000_000, 120_000, 0.32), (INF, 1_000_000, 0.36)],
        notes=[
            '2026 progressive scale: PLN 30,000 tax-free, 12% up to PLN 120,000, 32% above (+4% solidarity > PLN 1M).',
            'ZUS social & health insurance contributions apply separately. Standard VAT: 23%.',
            'Annual PIT filing deadline: April 30.',
        ],
        languages='Polish or English',
    ),
    'PT': _c(
        'PT', 'Portugal', 'Europe', 'AT', 'Autoridade Tributária e Aduaneira',
        'EUR', '€', 'IVA (VAT)', '23%', '2026', 'June 30',
        36_000, 10_000, 150_000, 2_000,
        [(8_342, 0, 0.125), (12_587, 8_342, 0.157), (17_838, 12_587, 0.212),
         (23_089, 17_838, 0.241), (29_397, 23_089, 0.311), (43_090, 29_397, 0.349),
         (46_566, 43_090, 0.431), (86_634, 46_566, 0.446), (INF, 86_634, 0.48)],
        notes=[
            '2026 IRS progressive brackets (12.5%–48%); solidarity surcharge adds 2.5% (>€80k) / 5% (>€250k).',
            'Healthcare (15%) and education (30%) receipts linked to NIF qualify for tax credits.',
            'Standard VAT (IVA) is 23%. Filing deadline: June 30.',
        ],
        languages='Portuguese or English',
    ),

    # ── ASIA-PACIFIC (17) ─────────────────────────────────────────────────────
    'PK': _c(
        'PK', 'Pakistan', 'Asia-Pacific', 'FBR', 'Federal Board of Revenue',
        'PKR', 'Rs. ', 'GST', '18%', '2026', 'September 30',
        2_400_000, 300_000, 12_000_000, 100_000,
        [(600_000, 0, 0.00), (1_200_000, 600_000, 0.01), (2_200_000, 1_200_000, 0.11),
         (3_200_000, 2_200_000, 0.23), (4_100_000, 3_200_000, 0.30), (INF, 4_100_000, 0.35)],
        deductibles={'Medical': 0.10, 'Education': 1.0, 'Zakat & Donation': 1.0},
        notes=[
            'Tax Year 2026 (FY 2025–26) FBR salaried slabs: Rs. 600,000 exempt, scaling 1% to 35%.',
            'Zakat, approved charitable donations, and qualifying education fees are deductible.',
            'Standard GST is 18%. File via FBR IRIS by September 30 to maintain Active Taxpayer status.',
        ],
        languages='English or Urdu',
    ),
    'IN': _c(
        'IN', 'India', 'Asia-Pacific', 'Income Tax Dept', 'Income Tax Department of India',
        'INR', '₹', 'GST', '18%', '2025–26', 'July 31',
        1_800_000, 300_000, 10_000_000, 50_000,
        [(400_000, 0, 0.00), (800_000, 400_000, 0.05), (1_200_000, 800_000, 0.10),
         (1_600_000, 1_200_000, 0.15), (2_000_000, 1_600_000, 0.20), (2_400_000, 2_000_000, 0.25),
         (INF, 2_400_000, 0.30)],
        standard_deduction=75_000,
        notes=[
            'FY 2025–26 New Tax Regime slabs with ₹75,000 salaried standard deduction.',
            'Section 87A rebate makes resident taxable income up to ₹12,00,000 effectively tax-free.',
            '4% Health & Education Cess applies on tax due. ITR filing deadline: July 31.',
        ],
        languages='English or Hindi',
    ),
    'BD': _c(
        'BD', 'Bangladesh', 'Asia-Pacific', 'NBR', 'National Board of Revenue',
        'BDT', '৳', 'VAT', '15%', '2025–26', 'November 30',
        1_200_000, 200_000, 6_000_000, 50_000,
        [(375_000, 0, 0.00), (675_000, 375_000, 0.10), (1_075_000, 675_000, 0.15),
         (1_575_000, 1_075_000, 0.20), (3_575_000, 1_575_000, 0.25), (INF, 3_575_000, 0.30)],
        notes=[
            'FY 2025–26 general resident slabs (BDT 375,000 tax-free; higher for women/seniors).',
            'Standard VAT is 15%. Annual return deadline: November 30.',
        ],
        languages='English or Bengali',
    ),
    'SG': _c(
        'SG', 'Singapore', 'Asia-Pacific', 'IRAS', 'Inland Revenue Authority of Singapore',
        'SGD', 'S$', 'GST', '9%', 'YA 2026', 'April 18',
        96_000, 20_000, 600_000, 5_000,
        [(20_000, 0, 0.00), (30_000, 20_000, 0.02), (40_000, 30_000, 0.035),
         (80_000, 40_000, 0.07), (120_000, 80_000, 0.115), (160_000, 120_000, 0.15),
         (200_000, 160_000, 0.18), (240_000, 200_000, 0.19), (280_000, 240_000, 0.195),
         (320_000, 280_000, 0.20), (500_000, 320_000, 0.22), (1_000_000, 500_000, 0.23), (INF, 1_000_000, 0.24)],
        notes=[
            'YA 2026 resident progressive brackets (0% up to S$20,000; top rate 24% over S$1M).',
            'CPF contributions, course fees, and IPC donations (250% deduction) reduce chargeable income.',
            'GST is 9%. e-Filing deadline: April 18.',
        ],
    ),
    'MY': _c(
        'MY', 'Malaysia', 'Asia-Pacific', 'LHDN', 'Inland Revenue Board of Malaysia (LHDN)',
        'MYR', 'RM ', 'SST', '6%–8%', 'YA 2026', 'April 30',
        96_000, 20_000, 600_000, 5_000,
        [(5_000, 0, 0.00), (20_000, 5_000, 0.01), (35_000, 20_000, 0.03), (50_000, 35_000, 0.06),
         (70_000, 50_000, 0.11), (100_000, 70_000, 0.19), (400_000, 100_000, 0.25),
         (600_000, 400_000, 0.26), (2_000_000, 600_000, 0.28), (INF, 2_000_000, 0.30)],
        standard_deduction=9_000,
        notes=[
            'YA 2026 resident brackets with RM 9,000 individual relief.',
            'Additional reliefs available for medical (up to RM 10,000), education, lifestyle, and Zakat rebate.',
            'Salaried e-Filing deadline: April 30.',
        ],
        languages='English or Malay',
    ),
    'ID': _c(
        'ID', 'Indonesia', 'Asia-Pacific', 'DJP', 'Directorate General of Taxes (DJP)',
        'IDR', 'Rp ', 'PPN (VAT)', '12%', '2026', 'March 31',
        180_000_000, 50_000_000, 1_500_000_000, 10_000_000,
        [(60_000_000, 0, 0.05), (250_000_000, 60_000_000, 0.15), (500_000_000, 250_000_000, 0.25),
         (5_000_000_000, 500_000_000, 0.30), (INF, 5_000_000_000, 0.35)],
        standard_deduction=54_000_000,
        notes=[
            'Resident PPh 21 brackets with Rp 54,000,000 single non-taxable allowance (PTKP).',
            'Approved Zakat/religious donations are deductible. Individual SPT deadline: March 31.',
        ],
        languages='Indonesian or English',
    ),
    'TH': _c(
        'TH', 'Thailand', 'Asia-Pacific', 'RD', 'Revenue Department of Thailand',
        'THB', '฿', 'VAT', '7%', '2026', 'March 31',
        720_000, 150_000, 6_000_000, 30_000,
        [(150_000, 0, 0.00), (300_000, 150_000, 0.05), (500_000, 300_000, 0.10),
         (750_000, 500_000, 0.15), (1_000_000, 750_000, 0.20), (2_000_000, 1_000_000, 0.25),
         (5_000_000, 2_000_000, 0.30), (INF, 5_000_000, 0.35)],
        standard_deduction=160_000,
        notes=[
            'Progressive brackets (0%–35%) after standard expense (฿100k) + personal allowance (฿60k).',
            'Standard VAT is 7%. Filing deadline: March 31 (early April online).',
        ],
        languages='Thai or English',
    ),
    'VN': _c(
        'VN', 'Vietnam', 'Asia-Pacific', 'GDT', 'General Department of Taxation',
        'VND', '₫', 'VAT', '10%', '2026', 'April 30',
        360_000_000, 100_000_000, 2_000_000_000, 20_000_000,
        [(120_000_000, 0, 0.05), (360_000_000, 120_000_000, 0.10), (720_000_000, 360_000_000, 0.20),
         (1_200_000_000, 720_000_000, 0.30), (INF, 1_200_000_000, 0.35)],
        standard_deduction=186_000_000,
        notes=[
            'Reformed 5-band annualized PIT schedule (5%–35%) with VND 15.5M/month personal deduction.',
            'Dependent deduction is VND 6.2M/month per dependent. Standard VAT: 10%.',
        ],
        languages='Vietnamese or English',
    ),
    'PH': _c(
        'PH', 'Philippines', 'Asia-Pacific', 'BIR', 'Bureau of Internal Revenue',
        'PHP', '₱', 'VAT', '12%', '2026', 'April 15',
        720_000, 180_000, 5_000_000, 30_000,
        [(250_000, 0, 0.00), (400_000, 250_000, 0.15), (800_000, 400_000, 0.20),
         (2_000_000, 800_000, 0.25), (8_000_000, 2_000_000, 0.30), (INF, 8_000_000, 0.35)],
        notes=[
            'TRAIN Law graduated brackets: ₱250,000 exempt, scaling 15% to 35%.',
            'Standard VAT is 12%. Annual ITR filing deadline: April 15.',
        ],
        languages='English or Filipino',
    ),
    'LK': _c(
        'LK', 'Sri Lanka', 'Asia-Pacific', 'IRD', 'Inland Revenue Department',
        'LKR', 'LKR ', 'VAT', '18%', '2025–26', 'November 30',
        3_000_000, 600_000, 12_000_000, 100_000,
        [(1_000_000, 0, 0.06), (1_500_000, 1_000_000, 0.18), (2_000_000, 1_500_000, 0.24),
         (2_500_000, 2_000_000, 0.30), (INF, 2_500_000, 0.36)],
        standard_deduction=1_800_000,
        notes=[
            '2025–26 resident personal relief is LKR 1,800,000/year, followed by 6%–36% slabs.',
            'Standard VAT is 18%. Annual return deadline: November 30.',
        ],
    ),
    'CN': _c(
        'CN', 'China', 'Asia-Pacific', 'STA', 'State Taxation Administration',
        'CNY', '¥', 'VAT', '13%', '2026', 'June 30',
        240_000, 60_000, 1_500_000, 10_000,
        [(36_000, 0, 0.03), (144_000, 36_000, 0.10), (300_000, 144_000, 0.20),
         (420_000, 300_000, 0.25), (660_000, 420_000, 0.30), (960_000, 660_000, 0.35), (INF, 960_000, 0.45)],
        standard_deduction=60_000,
        notes=[
            'Comprehensive income brackets (3%–45%) after ¥60,000 annual standard deduction.',
            'Special additional deductions cover children’s education, serious medical costs, housing, and elder care.',
            'Annual reconciliation deadline: June 30.',
        ],
        languages='Chinese or English',
    ),
    'JP': _c(
        'JP', 'Japan', 'Asia-Pacific', 'NTA', 'National Tax Agency (Kokuzeicho)',
        'JPY', '¥', 'Consumption Tax', '10%', '2026', 'March 15',
        6_500_000, 1_500_000, 45_000_000, 250_000,
        [(1_950_000, 0, 0.05), (3_300_000, 1_950_000, 0.10), (6_950_000, 3_300_000, 0.20),
         (9_000_000, 6_950_000, 0.23), (18_000_000, 9_000_000, 0.33), (40_000_000, 18_000_000, 0.40),
         (INF, 40_000_000, 0.45)],
        standard_deduction=480_000,
        notes=[
            'National progressive brackets (5%–45%); 2.1% reconstruction surtax + ~10% local inhabitant tax are additional.',
            'Medical expenses above ¥100,000/year and Furusato Nozei donations qualify for deductions.',
            'Standard Consumption Tax is 10%. Kakutei Shinkoku deadline: March 15.',
        ],
        languages='Japanese or English',
    ),
    'KR': _c(
        'KR', 'South Korea', 'Asia-Pacific', 'NTS', 'National Tax Service',
        'KRW', '₩', 'VAT', '10%', '2026', 'May 31',
        60_000_000, 15_000_000, 500_000_000, 5_000_000,
        [(14_000_000, 0, 0.06), (50_000_000, 14_000_000, 0.15), (88_000_000, 50_000_000, 0.24),
         (150_000_000, 88_000_000, 0.35), (300_000_000, 150_000_000, 0.38), (500_000_000, 300_000_000, 0.40),
         (1_000_000_000, 500_000_000, 0.42), (INF, 1_000_000_000, 0.45)],
        notes=[
            'National progressive brackets (6%–45%); a 10% local income surtax applies on top.',
            'Tax credits apply for medical, education, and charitable expenses. Standard VAT: 10%.',
            'Global income tax filing deadline: May 31.',
        ],
        languages='Korean or English',
    ),
    'TW': _c(
        'TW', 'Taiwan', 'Asia-Pacific', 'NTB', 'National Taxation Bureau',
        'TWD', 'NT$', 'VAT', '5%', '2026', 'May 31',
        1_200_000, 300_000, 6_000_000, 50_000,
        [(610_000, 0, 0.05), (1_380_000, 610_000, 0.12), (2_770_000, 1_380_000, 0.20),
         (5_190_000, 2_770_000, 0.30), (INF, 5_190_000, 0.40)],
        standard_deduction=446_000,
        notes=[
            '2026 resident brackets (5%–40%) after personal exemption + standard/salary deductions.',
            'Standard VAT is 5%. Filing deadline: May 31.',
        ],
        languages='Traditional Chinese or English',
    ),
    'HK': _c(
        'HK', 'Hong Kong', 'Asia-Pacific', 'IRD', 'Inland Revenue Department',
        'HKD', 'HK$', 'Sales Tax', '0%', '2025/26', 'June 2',
        480_000, 120_000, 3_000_000, 20_000,
        [(50_000, 0, 0.02), (100_000, 50_000, 0.06), (150_000, 100_000, 0.10),
         (200_000, 150_000, 0.14), (INF, 200_000, 0.17)],
        standard_deduction=132_000,
        notes=[
            'Salaries tax progressive rates (2%–17%) after HK$132,000 basic allowance (capped at 15%/16% standard rate).',
            'No VAT or GST in Hong Kong. Charitable donations & self-education costs are deductible.',
        ],
        languages='English or Cantonese',
    ),
    'AU': _c(
        'AU', 'Australia', 'Asia-Pacific', 'ATO', 'Australian Taxation Office',
        'AUD', 'A$', 'GST', '10%', '2026–27', 'October 31',
        95_000, 20_000, 350_000, 5_000,
        [(18_200, 0, 0.00), (45_000, 18_200, 0.15), (135_000, 45_000, 0.30),
         (190_000, 135_000, 0.37), (INF, 190_000, 0.45)],
        notes=[
            '2026–27 resident income tax brackets (first A$18,200 tax-free; 15% band from July 2026).',
            'Mandatory 2% Medicare levy applies separately. GST is 10%.',
            'Work-related education and DGR charity donations are deductible. Filing deadline: Oct 31.',
        ],
    ),
    'NZ': _c(
        'NZ', 'New Zealand', 'Asia-Pacific', 'IRD', 'Inland Revenue Department',
        'NZD', 'NZ$', 'GST', '15%', '2026', 'July 7',
        80_000, 15_000, 300_000, 5_000,
        [(15_600, 0, 0.105), (53_500, 15_600, 0.175), (78_100, 53_500, 0.30),
         (180_000, 78_100, 0.33), (INF, 180_000, 0.39)],
        notes=[
            'Progressive PAYE brackets (10.5%–39%). ACC earners’ levy applies separately.',
            'Standard GST is 15%. Approved charitable donations earn a 33.33% tax credit.',
        ],
    ),

    # ── MIDDLE EAST & AFRICA (10) ─────────────────────────────────────────────
    'AE': _c(
        'AE', 'United Arab Emirates', 'Middle East & Africa', 'FTA', 'Federal Tax Authority',
        'AED', 'AED ', 'VAT', '5%', '2026', 'N/A (No PIT)',
        240_000, 60_000, 1_500_000, 10_000,
        [(INF, 0, 0.00)],
        deductibles={},
        notes=[
            '0% personal income tax on employment salaries, wages, and personal income.',
            'Standard VAT is 5% on goods and services (tracked via your receipts).',
            '9% Corporate Tax applies only to business net profits exceeding AED 375,000.',
        ],
        languages='English or Arabic',
    ),
    'SA': _c(
        'SA', 'Saudi Arabia', 'Middle East & Africa', 'ZATCA', 'Zakat, Tax and Customs Authority',
        'SAR', 'SAR ', 'VAT', '15%', '2026', 'N/A (No PIT)',
        240_000, 60_000, 1_500_000, 10_000,
        [(INF, 0, 0.00)],
        deductibles={},
        notes=[
            '0% personal income tax on employment salaries for Saudi nationals and expats.',
            'Standard VAT is 15% on purchases (tracked via your uploaded receipts).',
            'Zakat (2.5%) or business income tax (20% for non-Saudi commercial activity) applies separately.',
        ],
        languages='English or Arabic',
    ),
    'QA': _c(
        'QA', 'Qatar', 'Middle East & Africa', 'GTA', 'General Tax Authority',
        'QAR', 'QAR ', 'VAT', '0%', '2026', 'N/A (No PIT)',
        240_000, 60_000, 1_500_000, 10_000,
        [(INF, 0, 0.00)],
        deductibles={},
        notes=[
            '0% personal income tax on individual salaries and wages.',
            'No general VAT currently in force; excise taxes apply to select goods.',
            '10% tax applies only to locally sourced commercial business profits.',
        ],
        languages='English or Arabic',
    ),
    'KW': _c(
        'KW', 'Kuwait', 'Middle East & Africa', 'MoF', 'Ministry of Finance',
        'KWD', 'KWD ', 'VAT', '0%', '2026', 'N/A (No PIT)',
        18_000, 3_000, 120_000, 1_000,
        [(INF, 0, 0.00)],
        deductibles={},
        notes=[
            '0% personal income tax on salaries and wages.',
            'No general VAT currently implemented in Kuwait.',
        ],
        languages='English or Arabic',
    ),
    'OM': _c(
        'OM', 'Oman', 'Middle East & Africa', 'OTA', 'Oman Tax Authority',
        'OMR', 'OMR ', 'VAT', '5%', '2026', 'N/A until 2028',
        24_000, 6_000, 120_000, 1_000,
        [(INF, 0, 0.00)],
        deductibles={},
        notes=[
            '0% personal income tax in 2026 (5% PIT on incomes above OMR 42,000 takes effect Jan 1, 2028).',
            'Standard VAT is 5% on most goods and services.',
        ],
        languages='English or Arabic',
    ),
    'EG': _c(
        'EG', 'Egypt', 'Middle East & Africa', 'ETA', 'Egyptian Tax Authority',
        'EGP', 'EGP ', 'VAT', '14%', '2026', 'March 31',
        240_000, 40_000, 2_000_000, 10_000,
        [(40_000, 0, 0.00), (55_000, 40_000, 0.10), (70_000, 55_000, 0.15),
         (200_000, 70_000, 0.20), (400_000, 200_000, 0.225), (1_200_000, 400_000, 0.25), (INF, 1_200_000, 0.275)],
        standard_deduction=20_000,
        notes=[
            'Progressive brackets (0%–27.5%) plus EGP 20,000 annual employment personal exemption.',
            'Standard VAT is 14%. Annual return deadline: March 31.',
        ],
        languages='Arabic or English',
    ),
    'TR': _c(
        'TR', 'Turkey', 'Middle East & Africa', 'GİB', 'Turkish Revenue Administration (GİB)',
        'TRY', '₺', 'KDV (VAT)', '20%', '2026', 'March 31',
        900_000, 150_000, 8_000_000, 50_000,
        [(190_000, 0, 0.15), (400_000, 190_000, 0.20), (1_500_000, 400_000, 0.27),
         (5_300_000, 1_500_000, 0.35), (INF, 5_300_000, 0.40)],
        notes=[
            '2026 employment income brackets (15%–40%). Minimum-wage portion is exempt from income tax.',
            'Standard VAT (KDV) is 20%. Annual declaration deadline: March 31.',
        ],
        languages='Turkish or English',
    ),
    'ZA': _c(
        'ZA', 'South Africa', 'Middle East & Africa', 'SARS', 'South African Revenue Service',
        'ZAR', 'R ', 'VAT', '15%', '2025/26', 'October',
        480_000, 95_000, 2_500_000, 20_000,
        [(237_100, 0, 0.18), (370_500, 237_100, 0.26), (512_800, 370_500, 0.31),
         (673_000, 512_800, 0.36), (857_900, 673_000, 0.39), (1_817_000, 857_900, 0.41), (INF, 1_817_000, 0.45)],
        standard_deduction=95_750,
        notes=[
            '2025/26 SARS brackets (18%–45%); primary rebate exempts under-65 income up to R95,750.',
            'Medical scheme tax credits & Section 18A donations reduce tax payable. Standard VAT: 15%.',
        ],
    ),
    'NG': _c(
        'NG', 'Nigeria', 'Middle East & Africa', 'FIRS', 'Federal Inland Revenue Service',
        'NGN', '₦', 'VAT', '7.5%', '2026', 'March 31',
        6_000_000, 800_000, 60_000_000, 500_000,
        [(800_000, 0, 0.00), (3_000_000, 800_000, 0.15), (12_000_000, 3_000_000, 0.18),
         (25_000_000, 12_000_000, 0.21), (50_000_000, 25_000_000, 0.23), (INF, 50_000_000, 0.25)],
        notes=[
            'Updated progressive PIT bands: first ₦800,000 exempt, scaling 15% up to 25% above ₦50M.',
            'Standard VAT is 7.5%. Annual filing deadline: March 31.',
        ],
    ),
    'KE': _c(
        'KE', 'Kenya', 'Middle East & Africa', 'KRA', 'Kenya Revenue Authority',
        'KES', 'KES ', 'VAT', '16%', '2026', 'June 30',
        1_800_000, 288_000, 12_000_000, 100_000,
        [(288_000, 0, 0.10), (388_000, 288_000, 0.25), (6_000_000, 388_000, 0.30),
         (9_600_000, 6_000_000, 0.325), (INF, 9_600_000, 0.35)],
        notes=[
            'KRA PAYE brackets (10%–35%). Resident personal relief credit of KES 28,800/year reduces tax due.',
            'Standard VAT is 16%. Annual iTax filing deadline: June 30.',
        ],
        languages='English or Swahili',
    ),
}

DEFAULT_COUNTRY_CODE = 'PK'
LAST_VERIFIED_DATE = '2026-11-29'

# Country-specific self-employment / social contribution add-on rates (approx. national statutory rates)
# Format: code -> (rate, label, taxable_share_of_net)
SELF_EMPLOYMENT_RULES: dict[str, tuple[float, str, float]] = {
    'US': (0.153, 'Self-Employment Tax (Social Security & Medicare)', 0.9235),
    'GB': (0.06,  'Class 4 National Insurance (Self-Employed)', 1.0),
    'CA': (0.119, 'CPP Self-Employed Contribution (both halves)', 1.0),
    'DE': (0.186, 'Statutory Pension / Social Contribution (est.)', 1.0),
    'FR': (0.212, 'URSSAF Self-Employed Social Contributions (est.)', 1.0),
    'IT': (0.26,  'INPS Gestione Separata Contribution (est.)', 1.0),
    'ES': (0.15,  'Autónomo Social Security Contribution (est.)', 1.0),
    'NL': (0.0532, 'Zvw Healthcare Contribution (Self-Employed)', 1.0),
    'AU': (0.02,  'Medicare Levy (Resident)', 1.0),
    'NZ': (0.016, 'ACC Earner & Work Levy (est.)', 1.0),
    'PK': (0.05,  'Non-Salaried / Business Slab Differential (est.)', 1.0),
    'IN': (0.04,  'Health & Education Cess (4% on tax)', 1.0),
    'SG': (0.08,  'MediSave Self-Employed Contribution (est.)', 1.0),
    'JP': (0.10,  'National Pension & Health Insurance (est.)', 1.0),
    'KR': (0.09,  'National Pension Contribution (Self-Employed)', 1.0),
    'IE': (0.041, 'PRSI Class S (Self-Employed)', 1.0),
    'SE': (0.2897, 'Egenavgifter (Self-Employed Social Fees)', 1.0),
    'NO': (0.11,  'Trygdeavgift Self-Employed NIC', 1.0),
    'BR': (0.20,  'INSS Autonomous Contribution (est.)', 1.0),
    'ZA': (0.00,  'Provisional Tax (same PIT slabs, no separate SE levy)', 1.0),
    'AE': (0.00,  '0% PIT (9% Corporate Tax only on profits > AED 375K)', 1.0),
    'SA': (0.025, 'Zakat (2.5%) / Commercial Tax applies separately', 1.0),
}

# Countries whose brackets are national/federal baselines or formula approximations
APPROXIMATE_COUNTRIES = {'US', 'CA', 'DE', 'ES', 'IT', 'CH', 'SE', 'DK', 'JP', 'KR', 'AR', 'BR', 'MX'}


def get_country(code: str | None) -> dict:
    key = str(code or DEFAULT_COUNTRY_CODE).upper().strip()
    c = dict(COUNTRIES.get(key, COUNTRIES[DEFAULT_COUNTRY_CODE]))
    c['last_verified'] = LAST_VERIFIED_DATE
    c['accuracy_note'] = (
        'National/federal estimate — state, provincial, municipal, or formula adjustments may apply.'
        if c['code'] in APPROXIMATE_COUNTRIES
        else 'National statutory personal income tax brackets (single-filer baseline).'
    )
    se = SELF_EMPLOYMENT_RULES.get(c['code'])
    if se:
        c['se_rate'], c['se_label'], c['se_base_factor'] = se
    else:
        c['se_rate'], c['se_label'], c['se_base_factor'] = (
            0.05 if any(r > 0 for _, _, r in c['slabs']) else 0.0,
            'Estimated Self-Employed Social / Business Contribution',
            1.0,
        )
    return c


def list_countries_summary() -> list[dict]:
    """Compact country list for the frontend country picker."""
    return sorted(
        [
            {
                'code': c['code'],
                'name': c['name'],
                'region': c['region'],
                'authority': c['authority'],
                'authority_full': c['authority_full'],
                'currency_code': c['currency_code'],
                'currency_symbol': c['currency_symbol'],
                'sales_tax_label': c['sales_tax_label'],
                'standard_vat': c['standard_vat'],
                'tax_year': c['tax_year'],
                'filing_deadline': c['filing_deadline'],
                'default_income': c['default_income'],
                'slider_min': c['slider_min'],
                'slider_max': c['slider_max'],
                'slider_step': c['slider_step'],
                'languages': c['languages'],
                'last_verified': LAST_VERIFIED_DATE,
            }
            for c in COUNTRIES.values()
        ],
        key=lambda x: x['name'],
    )


def format_currency(amount: float, country: dict) -> str:
    sym = country['currency_symbol']
    return f'{sym}{amount:,.2f}'
