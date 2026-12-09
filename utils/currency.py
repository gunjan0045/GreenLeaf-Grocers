from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def format_inr(value) -> str:
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if not amount.is_finite():
            amount = Decimal("0.00")
    except (InvalidOperation, TypeError, ValueError):
        amount = Decimal("0.00")

    absolute_amount = abs(amount)
    whole, paise = f"{absolute_amount:.2f}".split(".")
    if len(whole) > 3:
        last_three = whole[-3:]
        remaining = whole[:-3]
        groups = []
        while remaining:
            groups.insert(0, remaining[-2:])
            remaining = remaining[:-2]
        whole = ",".join(groups + [last_three])
    sign = "-" if amount < 0 else ""
    return f"{sign}₹{whole}.{paise}"