"""Master data for the fictional 'Meridian Pharma APAC' group (mock SAP).

Fictional company, products and figures - for testing the pipeline at scale only.
"""

# code: (legal entity, currency, units of currency per 1 MYR (approx.), business size vs MY, decimals)
COMPANIES = {
    "MY01": ("Meridian Pharma (Malaysia) Sdn Bhd", "MYR", 1.0, 1.0, 2),
    "SG01": ("Meridian Pharma Singapore Pte Ltd", "SGD", 0.29, 0.9, 2),
    "TH01": ("Meridian Pharma (Thailand) Co Ltd", "THB", 7.6, 1.3, 2),
    "ID01": ("PT Meridian Pharma Indonesia", "IDR", 3500.0, 1.7, 0),
    "PH01": ("Meridian Pharma Philippines Inc", "PHP", 12.6, 1.1, 2),
    "VN01": ("Meridian Pharma Vietnam Co Ltd", "VND", 5600.0, 0.8, 0),
}

# cost-centre suffix: (department, description, headcount)
COST_CENTRES = {
    "1110": ("Commercial", "Oncology BU", 35),
    "1120": ("Commercial", "Cardio-metabolic BU", 35),
    "1130": ("Commercial", "Respiratory BU", 35),
    "1140": ("Commercial", "Vaccines BU", 35),
    "1150": ("Commercial", "Key accounts & tenders", 12),
    "1160": ("Commercial", "Marketing", 10),
    "1170": ("Commercial", "Market access", 6),
    "1180": ("Commercial", "Commercial excellence", 5),
    "2110": ("Medical & Regulatory", "Medical affairs", 10),
    "2120": ("Medical & Regulatory", "Regulatory affairs", 8),
    "2130": ("Medical & Regulatory", "Pharmacovigilance", 4),
    "2140": ("Medical & Regulatory", "Clinical operations", 12),
    "3110": ("Supply Chain", "Demand planning", 5),
    "3120": ("Supply Chain", "Warehouse & distribution", 20),
    "3130": ("Supply Chain", "Quality assurance", 8),
    "3140": ("Supply Chain", "Procurement", 5),
    "4110": ("G&A", "Finance", 18),
    "4120": ("G&A", "Human resources", 8),
    "4130": ("G&A", "IT", 10),
    "4140": ("G&A", "Legal & compliance", 5),
    "4150": ("G&A", "General management", 6),
}
BU_CCS = ["1110", "1120", "1130", "1140"]


def cc_code(company: str, suffix: str) -> str:
    return f"{company[:2]}{suffix}"          # e.g. MY1110


GL_TEXT = {
    # balance sheet
    113100: "Bank - operating account", 140000: "Trade receivables", 150000: "Inventory - finished goods",
    160000: "Accumulated depreciation", 170000: "Accumulated amortisation", 211000: "Trade payables",
    220000: "Accrued payroll", 230000: "Rebate & chargeback accrual",
    # gross sales by channel
    400100: "Gross sales - government hospitals", 400200: "Gross sales - private hospitals",
    400300: "Gross sales - retail pharmacy", 400400: "Gross sales - distributors",
    # gross-to-net
    450100: "Rebates", 450200: "Chargebacks", 450300: "Returns provision", 450400: "Trade discounts",
    # cost of goods sold
    500100: "Standard cost of goods sold", 500200: "Purchase price variance",
    500300: "Inventory write-off (expiry)", 500400: "Inbound freight & duties",
    # selling & marketing
    610100: "Sales force salaries", 610110: "Sales force employer contributions",
    610200: "Sales incentives", 610300: "HCP engagement & medical education",
    610400: "Product samples", 610500: "Promotional materials", 610600: "Digital marketing",
    610700: "Field force travel", 610800: "Market access & HTA",
    # medical & regulatory
    620100: "Medical & regulatory salaries", 620110: "Medical employer contributions",
    620200: "Regulatory registration fees", 620300: "Pharmacovigilance services",
    620400: "Medical information & KOL advisory",
    # R&D
    630100: "Local clinical trials", 630200: "Investigator fees", 630300: "CRO fees",
    # distribution & logistics
    640100: "3PL warehousing", 640200: "Cold-chain distribution", 640300: "Outbound freight",
    640400: "Supply chain salaries", 640410: "Supply chain employer contributions",
    # G&A
    650100: "Administrative salaries", 650110: "Administrative employer contributions",
    650200: "Office rent", 650300: "IT & software", 650400: "Professional fees",
    650500: "Insurance", 650600: "Utilities", 650700: "Training & recruitment",
    # D&A
    660100: "Depreciation - PPE", 660200: "Amortisation - software",
    # deliberately NOT in mapping.xlsx - only used by --inject-errors
    690100: "Foreign exchange loss",
}

# Payroll GLs by department: (salary GL, employer contribution GL)
PAYROLL_GL = {"Commercial": (610100, 610110), "Medical & Regulatory": (620100, 620110),
              "Supply Chain": (640400, 640410), "G&A": (650100, 650110)}

# Supplier invoices: (GL, cost-centre suffixes, monthly amount in MYR for MY01, invoices per month)
AP_SPEND = [
    (610300, BU_CCS, 900_000, 60), (610400, BU_CCS, 250_000, 20), (610500, ["1160"], 180_000, 25),
    (610600, ["1160"], 300_000, 20), (610700, BU_CCS + ["1150"], 220_000, 80),
    (610800, ["1170"], 120_000, 8), (620200, ["2120"], 90_000, 10), (620300, ["2130"], 60_000, 4),
    (620400, ["2110"], 150_000, 15), (630100, ["2140"], 600_000, 12), (630200, ["2140"], 250_000, 30),
    (630300, ["2140"], 350_000, 4), (640100, ["3120"], 420_000, 4), (640200, ["3120"], 380_000, 30),
    (640300, ["3120"], 260_000, 40), (650200, ["4150"], 210_000, 1), (650300, ["4130"], 230_000, 15),
    (650400, ["4110", "4140"], 150_000, 8), (650500, ["4110"], 60_000, 1),
    (650600, ["4150"], 45_000, 3), (650700, ["4120"], 70_000, 10),
]

# Sales channels: (gross sales GL, share of sales)
CHANNELS = [(400100, 0.30), (400200, 0.30), (400300, 0.25), (400400, 0.15)]
# BU share of sales
BU_SHARE = {"1110": 0.38, "1120": 0.30, "1130": 0.20, "1140": 0.12}
# Gross-to-net as share of gross sales: (GL, share)
GTN = [(450100, 0.060), (450200, 0.030), (450300, 0.015), (450400, 0.020)]

GROSS_SALES_MY_MONTH = 28_000_000      # MYR, MY01 baseline
INVOICES_PER_MONTH = 1_400             # per company
AVG_MONTHLY_PAY_MYR = 10_000
EMPLOYER_ONCOST = 0.18
SEASONALITY = {1: 0.92, 2: 0.90, 3: 1.02, 4: 0.97, 5: 1.00, 6: 1.04,
               7: 0.98, 8: 1.01, 9: 1.03, 10: 1.05, 11: 1.08, 12: 1.15}
