"""Static reference data shared by the generator, the ETL and the database seed."""
from __future__ import annotations

# (code, name, risk_tier 1=low 2=medium 3=high, share of customers)
COUNTRIES: list[tuple[str, str, int, float]] = [
    ("IN", "India", 1, 0.72),
    ("US", "United States", 1, 0.06),
    ("GB", "United Kingdom", 1, 0.04),
    ("AE", "United Arab Emirates", 2, 0.05),
    ("SG", "Singapore", 1, 0.04),
    ("DE", "Germany", 1, 0.02),
    ("BR", "Brazil", 2, 0.015),
    ("NG", "Nigeria", 3, 0.02),
    ("RU", "Russia", 3, 0.015),
    ("PK", "Pakistan", 3, 0.01),
]

COUNTRY_CODES = [c[0] for c in COUNTRIES]
COUNTRY_TIER = {c[0]: c[2] for c in COUNTRIES}

MCC_CODES = ["5411", "5812", "5311", "4121", "5999", "5732", "7011", "4829", "6011", "5912"]

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Ishaan", "Rohan", "Kabir", "Arjun", "Sai", "Ananya", "Diya",
    "Isha", "Kavya", "Meera", "Priya", "Riya", "Saanvi", "Neha", "Tara", "Zoya", "Aisha",
]
LAST_NAMES = [
    "Sharma", "Verma", "Gupta", "Singh", "Patel", "Mehta", "Reddy", "Nair", "Iyer", "Khan",
    "Das", "Joshi", "Kapoor", "Malhotra", "Bose", "Chopra", "Rao", "Menon", "Shah", "Jain",
]

TRANSACTION_TYPES = ["TRANSFER", "CASH_OUT", "PAYMENT", "CASH_IN", "DEBIT"]

CHANNEL_BY_TYPE: dict[str, tuple[list[str], list[float]]] = {
    "PAYMENT": (["POS", "ONLINE", "MOBILE"], [0.35, 0.40, 0.25]),
    "TRANSFER": (["MOBILE", "ONLINE"], [0.65, 0.35]),
    "CASH_OUT": (["ATM", "MOBILE"], [0.65, 0.35]),
    "CASH_IN": (["ATM", "MOBILE", "ONLINE"], [0.4, 0.4, 0.2]),
    "DEBIT": (["ONLINE", "MOBILE"], [0.5, 0.5]),
}

# Data window: PaySim covers 743 hourly steps (about 30 days).
DEFAULT_START_DATE = "2026-10-01"
N_STEPS = 743
