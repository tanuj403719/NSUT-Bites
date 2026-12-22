"""Splitting a hypothetical group delivery cost between students, in whole paise.

Pure functions with no database access, so they are easy to test. All amounts are integers (paise).
These are SIMULATION estimates only: not a checkout price, not an actual Swiggy delivery charge and not a
guaranteed saving. Taxes, packaging charges, platform fees and discounts are not included.
"""


# Splits total_fee_paise between basket_count baskets so the shares add up to EXACTLY the total.
# Everyone gets total // count; the leftover paise (total % count) go one each to the first baskets
# in the given order. Example: 6000 between 7 -> [858, 857, 857, 857, 857, 857, 857] (sum 6000).
# Returns an empty list when there are no baskets (nobody to share with, so no estimate).
def split_delivery_fee(total_fee_paise: int, basket_count: int) -> list[int]:
    if total_fee_paise < 0:
        raise ValueError("total_fee_paise must not be negative")
    if basket_count < 0:
        raise ValueError("basket_count must not be negative")
    if basket_count == 0:
        return []
    base_share, leftover_paise = divmod(total_fee_paise, basket_count)
    return [base_share + (1 if position < leftover_paise else 0) for position in range(basket_count)]


# Returns the share of the basket at `position` (0 = first in the agreed order) out of basket_count,
# using exactly the same rule as split_delivery_fee.
def share_at_position(total_fee_paise: int, basket_count: int, position: int) -> int:
    if not 0 <= position < basket_count:
        raise ValueError("position must be between 0 and basket_count - 1")
    return split_delivery_fee(total_fee_paise, basket_count)[position]
