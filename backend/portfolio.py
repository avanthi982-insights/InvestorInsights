# portfolio.py
from datetime import datetime

def portfolio_performance(current_price, qty, buy_price, buy_date_str):
    try:
        buy_date = datetime.strptime(buy_date_str, "%Y-%m-%d")
    except:
        # If invalid date, assume 1 year
        buy_date = datetime.now()

    invested = buy_price * qty
    current_value = current_price * qty
    profit_loss = current_value - invested

    days = (datetime.today() - buy_date).days
    years = max(days / 365.0, 0.0001)
    try:
        cagr = (current_value / invested) ** (1.0 / years) - 1 if invested > 0 else None
    except:
        cagr = None

    proj_5 = current_price * ((1 + (cagr or 0)) ** 5) if cagr is not None else None
    proj_10 = current_price * ((1 + (cagr or 0)) ** 10) if cagr is not None else None

    return {
        "invested": round(invested,2),
        "current_value": round(current_value,2),
        "profit_loss": round(profit_loss,2),
        "cagr_since_buy": round(cagr,4) if cagr is not None else None,
        "projection_5y_per_share": round(proj_5,2) if proj_5 is not None else None,
        "projection_10y_per_share": round(proj_10,2) if proj_10 is not None else None
    }
