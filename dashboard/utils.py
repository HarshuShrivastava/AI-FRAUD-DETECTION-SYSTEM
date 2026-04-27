from decimal import Decimal


def format_inr(amount) -> str:
    value = Decimal(amount).quantize(Decimal("0.01"))
    sign = "-" if value < 0 else ""
    value = abs(value)
    integer_part, decimal_part = f"{value:.2f}".split(".")

    if len(integer_part) <= 3:
        grouped = integer_part
    else:
        last_three = integer_part[-3:]
        leading = integer_part[:-3]
        chunks = []
        while len(leading) > 2:
            chunks.insert(0, leading[-2:])
            leading = leading[:-2]
        if leading:
            chunks.insert(0, leading)
        grouped = ",".join(chunks + [last_three])
    return f"{sign}₹{grouped}.{decimal_part}"
