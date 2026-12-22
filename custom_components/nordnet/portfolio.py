"""Normalize account values without confusing cash with portfolio value."""
from decimal import Decimal, InvalidOperation


def amount(data):
    if not isinstance(data, dict):
        return None
    value = data.get("value")
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def one_account(info, transactions):
    """Cash-adjusted change since morning; not time-weighted investment return.

    account_sum is cash. own_capital includes investments. Percentage uses
    morning own capital as denominator, independently of deposit timing.
    """
    if isinstance(info, list):
        if len(info) != 1:
            raise ValueError("Expected one account balance record")
        info = info[0]
    if not isinstance(info, dict):
        raise ValueError("Invalid account balance record")
    capital = info.get("own_capital", {})
    if not isinstance(capital, dict):
        raise ValueError("Missing portfolio own capital")
    currency = capital.get("currency", info.get("account_currency"))
    value = amount(capital)
    if not isinstance(currency, str) or len(currency) != 3 or value is None:
        raise ValueError("Missing portfolio own capital or currency")
    currency = currency.upper()
    morning_data = info.get("own_capital_morning", {})
    morning = amount(morning_data)
    if not isinstance(morning_data, dict) or str(morning_data.get("currency", currency)).upper() != currency:
        morning = None
    records = transactions if isinstance(transactions, list) else [transactions]
    flow = Decimal(0)
    for record in records:
        item = record.get("transactions", {}) if isinstance(record, dict) else {}
        val = amount(item)
        if val is None or str(item.get("currency", currency)).upper() != currency:
            flow = None
            break
        flow += val
    change = value - morning - flow if morning is not None and flow is not None else None
    return {"currency": currency, "value": value, "morning": morning, "change": change}


def aggregate(accounts):
    groups = {}
    for account in accounts:
        group = groups.setdefault(account["currency"], {"value": Decimal(0), "morning": Decimal(0), "change": Decimal(0), "account_count": 0})
        group["value"] += account["value"]
        group["account_count"] += 1
        for key in ("morning", "change"):
            if group[key] is None or account[key] is None:
                group[key] = None
            else:
                group[key] += account[key]
    for group in groups.values():
        baseline = group.pop("morning")
        group["change_percent"] = group["change"] / baseline * 100 if baseline is not None and baseline > 0 and group["change"] is not None else None
        for key in ("value", "change", "change_percent"):
            if group[key] is not None:
                group[key] = float(group[key].quantize(Decimal("0.01")))
    return groups
