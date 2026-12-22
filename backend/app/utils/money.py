"""Exact money conversion for INR amounts.

Amounts are converted to integer paise (1 rupee = 100 paise) using Decimal, never float, so there are
no rounding errors. Only amounts that are EXPLICITLY marked as rupees (with "₹", "Rs" or "INR") are
converted; a bare number from Swiggy could be rupees or paise, so it is never guessed.
"""

import re
from decimal import Decimal, InvalidOperation

_RUPEE_MARK = re.compile(r"(₹|\bRs\.?|\bINR\b)", re.IGNORECASE)
_AMOUNT = re.compile(r"\d[\d,]*(?:\.\d+)?")
PAISE_PER_RUPEE = Decimal(100)


# Converts a rupee amount (as a Decimal) to whole paise. Fails on negative values or fractions of a paisa.
def rupees_to_paise(rupees: Decimal) -> int:
    if rupees < 0:
        raise ValueError("Amount cannot be negative")
    paise = rupees * PAISE_PER_RUPEE
    if paise != paise.to_integral_value():
        raise ValueError("Amount has more than two decimal places")
    return int(paise)


# Reads text such as "₹1,249.50" and returns paise (124950). Returns None when the text does not clearly
# say "rupees" or does not hold exactly one valid amount, so an unclear value is never turned into money.
def labelled_rupees_to_paise(text: str | None) -> int | None:
    if not text or not _RUPEE_MARK.search(text) or "-" in text:
        return None
    amounts = _AMOUNT.findall(text)
    if len(amounts) != 1:
        return None
    try:
        return rupees_to_paise(Decimal(amounts[0].replace(",", "")))
    except (InvalidOperation, ValueError):
        return None
