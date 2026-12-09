"""Master data + 20-year business story for the fictional 'Meridian Pharma Group' (mock SAP).

Fictional company, products and figures. FX rates and tax rates are rough approximations for
realism only. Used to stress-test the pipeline over a long history with real-world style shocks.
"""
import math

FIRST_YEAR, LAST_YEAR = 2007, 2026

# code: entity, currency, country, local currency per 1 MYR (approx), size vs MY, decimals, tax rate, start
COMPANIES = {
    "MY01": ("Meridian Pharma (Malaysia) Sdn Bhd", "MYR", "MY", 1.0, 1.0, 2, 0.24, (2007, 1)),
    "SG01": ("Meridian Pharma Singapore Pte Ltd", "SGD", "SG", 0.29, 0.9, 2, 0.17, (2007, 1)),
    "TH01": ("Meridian Pharma (Thailand) Co Ltd", "THB", "TH", 7.6, 1.3, 2, 0.20, (2007, 1)),
    "AU01": ("Meridian Pharma Australia Pty Ltd", "AUD", "AU", 0.34, 2.2, 2, 0.30, (2007, 1)),
    "JP01": ("Meridian Pharma Japan KK", "JPY", "JP", 33.0, 6.0, 0, 0.30, (2007, 1)),
    "ID01": ("PT Meridian Pharma Indonesia", "IDR", "ID", 3500.0, 1.7, 0, 0.22, (2009, 1)),
    "PH01": ("Meridian Pharma Philippines Inc", "PHP", "PH", 12.6, 1.1, 2, 0.25, (2010, 7)),
    "CN01": ("Meridian Pharma (Shanghai) Co Ltd", "CNY", "CN", 1.6, 5.0, 2, 0.25, (2011, 1)),
    "IN01": ("Meridian Pharma India Pvt Ltd", "INR", "IN", 19.5, 2.5, 2, 0.25, (2013, 4)),
    "VN01": ("Meridian Pharma Vietnam Co Ltd", "VND", "VN", 5600.0, 0.8, 0, 0.20, (2015, 1)),
}
# local currency per 1 USD, roughly 2026 - for the TCURR file
USD_RATE = {"MYR": 4.4, "SGD": 1.3, "THB": 33.5, "AUD": 1.5, "JPY": 145.0, "IDR": 15500.0,
            "PHP": 56.0, "CNY": 7.1, "INR": 84.0, "VND": 25000.0}

# cost-centre suffix: (department, description, headcount at size 1.0 in 2026)
COST_CENTRES = {
    "1110": ("Commercial", "Oncology BU", 35), "1120": ("Commercial", "Cardio-metabolic BU", 35),
    "1130": ("Commercial", "Respiratory BU", 30), "1140": ("Commercial", "Vaccines BU", 25),
    "1150": ("Commercial", "Key accounts & tenders", 12), "1160": ("Commercial", "Marketing", 10),
    "1170": ("Commercial", "Market access", 6), "1180": ("Commercial", "Commercial excellence", 5),
    "2110": ("Medical & Regulatory", "Medical affairs", 10), "2120": ("Medical & Regulatory", "Regulatory affairs", 8),
    "2130": ("Medical & Regulatory", "Pharmacovigilance", 4), "2140": ("Medical & Regulatory", "Clinical operations", 12),
    "3110": ("Supply Chain", "Demand planning", 5), "3120": ("Supply Chain", "Warehouse & distribution", 20),
    "3130": ("Supply Chain", "Quality assurance", 8), "3140": ("Supply Chain", "Procurement", 5),
    "4110": ("G&A", "Finance & treasury", 18), "4120": ("G&A", "Human resources", 8), "4130": ("G&A", "IT", 10),
    "4140": ("G&A", "Legal & compliance", 5), "4150": ("G&A", "General management", 6),
}
BU_CCS = ["1110", "1120", "1130", "1140"]
BU_SHARE = {"1110": 0.30, "1120": 0.36, "1130": 0.22, "1140": 0.12}   # mix in 2007


def cc_code(company: str, suffix: str) -> str:
    return f"{company[:2]}{suffix}"


GL_TEXT = {
    # balance sheet
    113100: "Bank - operating account", 120000: "Property, plant & equipment", 140000: "Trade receivables",
    150000: "Inventory - finished goods", 160000: "Accumulated depreciation", 170000: "Accumulated amortisation",
    211000: "Trade payables", 220000: "Accrued payroll", 230000: "Rebate & chargeback accrual",
    240000: "Restructuring provision", 250000: "Income tax payable", 260000: "Intercompany loan",
    300000: "Share capital",
    # P&L
    400100: "Gross sales - government hospitals", 400200: "Gross sales - private hospitals",
    400300: "Gross sales - retail pharmacy", 400400: "Gross sales - distributors",
    450100: "Rebates", 450200: "Chargebacks", 450300: "Returns provision", 450400: "Trade discounts",
    500100: "Standard cost of goods sold", 500200: "Purchase price variance",
    500300: "Inventory write-off (expiry)", 500400: "Inbound freight & duties",
    610100: "Sales force salaries", 610110: "Sales force employer contributions", 610200: "Sales incentives",
    610300: "HCP engagement & medical education", 610400: "Product samples", 610500: "Promotional materials",
    610600: "Digital marketing", 610700: "Field force travel", 610800: "Market access & HTA",
    620100: "Medical & regulatory salaries", 620110: "Medical employer contributions",
    620200: "Regulatory registration fees", 620300: "Pharmacovigilance services",
    620400: "Medical information & KOL advisory",
    630100: "Local clinical trials", 630200: "Investigator fees", 630300: "CRO fees",
    640100: "3PL warehousing", 640200: "Cold-chain distribution", 640300: "Outbound freight",
    640400: "Supply chain salaries", 640410: "Supply chain employer contributions",
    650100: "Administrative salaries", 650110: "Administrative employer contributions",
    650200: "Office rent", 650300: "IT & software", 650400: "Professional fees", 650500: "Insurance",
    650600: "Utilities", 650700: "Training & recruitment",
    660100: "Depreciation - PPE", 660200: "Amortisation - software",
    670100: "Restructuring costs", 670200: "Impairment of intangible assets",
    710100: "Interest expense - intercompany loan", 710200: "Interest income - bank deposits",
    720100: "Foreign exchange (gain)/loss", 800100: "Income tax expense",
    690100: "Miscellaneous expense (not in mapping - used by --inject-errors)",
}
PAYROLL_GL = {"Commercial": (610100, 610110), "Medical & Regulatory": (620100, 620110),
              "Supply Chain": (640400, 640410), "G&A": (650100, 650110)}
# supplier spend: (GL, cost-centre suffixes, MYR per month at size 1.0 in 2026, invoices per month)
AP_SPEND = [
    (610300, BU_CCS, 900_000, 20), (610400, BU_CCS, 250_000, 6), (610500, ["1160"], 180_000, 8),
    (610600, ["1160"], 300_000, 6), (610700, BU_CCS + ["1150"], 220_000, 25), (610800, ["1170"], 120_000, 3),
    (620200, ["2120"], 90_000, 3), (620300, ["2130"], 60_000, 2), (620400, ["2110"], 150_000, 5),
    (630100, ["2140"], 650_000, 4), (630200, ["2140"], 260_000, 10), (630300, ["2140"], 380_000, 2),
    (640100, ["3120"], 420_000, 2), (640200, ["3120"], 380_000, 10), (640300, ["3120"], 260_000, 12),
    (650200, ["4150"], 210_000, 1), (650300, ["4130"], 230_000, 5), (650400, ["4110", "4140"], 150_000, 3),
    (650500, ["4110"], 60_000, 1), (650600, ["4150"], 45_000, 1), (650700, ["4120"], 70_000, 3),
]
CHANNELS = [(400100, 0.30), (400200, 0.30), (400300, 0.25), (400400, 0.15)]
GTN = [(450100, 0.060), (450200, 0.030), (450300, 0.015), (450400, 0.020)]
SEASONALITY = {1: 0.92, 2: 0.90, 3: 1.02, 4: 0.97, 5: 1.00, 6: 1.04,
               7: 0.98, 8: 1.01, 9: 1.03, 10: 1.05, 11: 1.08, 12: 1.15}
GROSS_SALES_MY_2026 = 28_000_000
SALES_DOCS_PER_MONTH = 300            # per company at size 1.0 (summary billing documents)
AVG_PAY_MYR_2026, PAY_INFLATION, ONCOST = 10_000, 0.035, 0.18
DSO_DAYS = {"MY": 110, "SG": 60, "TH": 120, "AU": 45, "JP": 75, "ID": 100, "PH": 95, "CN": 150,
            "IN": 90, "VN": 105}

# ------------------------------------------------------------------ the 20-year story
EVENTS = [
    ("2008-09 to 2009-12", "Global financial crisis: demand dips about 6%, restructuring in Q4 2009"),
    ("2012-01", "Respiratory franchise grows after new inhaler approvals"),
    ("2016-07 to 2017-06", "Patent cliff: cardio-metabolic blockbuster loses exclusivity, BU sales fall ~45%"),
    ("2016-12", "Restructuring of the commercial organisation after the patent cliff"),
    ("2018-03 onward", "New oncology medicine launched, ramps up over 3 years"),
    ("2020-04 to 2020-09", "COVID-19: elective care and hospital visits drop, sales ~10% lower"),
    ("2021-01 to 2022-06", "COVID-19 vaccine demand: vaccines BU sales up to ~3x"),
    ("2023-12", "Impairment of a discontinued respiratory brand"),
]


def global_index(year: int, month: int) -> float:
    """Underlying market growth ~5%/yr, 1.0 in 2026, with the financial-crisis and COVID dips."""
    t = (year - 2026) + (month - 6.5) / 12
    idx = math.exp(0.05 * t)
    ym = year * 100 + month
    if 200809 <= ym <= 200912:
        idx *= 0.94
    if 202004 <= ym <= 202009:
        idx *= 0.90
    return idx


def bu_multiplier(bu: str, year: int, month: int) -> float:
    ym = year * 100 + month
    if bu == "1120":                                    # patent cliff 2016-07 .. 2017-06, then flat low
        if ym >= 201707:
            return 0.55
        if ym >= 201607:
            k = (year - 2016) * 12 + month - 7
            return 1.0 - 0.45 * (k + 1) / 12
    if bu == "1110" and ym >= 201803:                   # oncology launch ramps over 36 months
        k = (year - 2018) * 12 + month - 3
        return 1.0 + 0.9 * min(1.0, (k + 1) / 36)
    if bu == "1130" and year >= 2012:                   # respiratory growth after approvals
        return 1.0 + 0.04 * min(year - 2011, 8)
    if bu == "1140":                                    # vaccines: COVID surge
        if 202101 <= ym <= 202112:
            return 3.0
        if 202201 <= ym <= 202206:
            return 2.0
    return 1.0


# one-off charges: (year, month, cc suffix, GL, MYR at size 1.0, text)
ONE_OFFS = [
    (2009, 12, "3120", 670100, 3_500_000, "Restructuring - supply chain consolidation"),
    (2016, 12, "1120", 670100, 6_000_000, "Restructuring - commercial reorganisation after LOE"),
    (2020, 6, "4150", 670100, 2_500_000, "Restructuring - COVID-19 cost programme"),
    (2023, 12, "1130", 670200, 4_000_000, "Impairment - discontinued respiratory brand"),
]
