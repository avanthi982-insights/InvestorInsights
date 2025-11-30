def calculate_future_value(current_price, cagr, years):
    future = current_price * ((1 + cagr) ** years)
    return round(future, 2)
