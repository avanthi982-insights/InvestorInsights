# suggestion_engine.py
import numpy as np

def score_credibility(row):
    score = 0
    # 1) Consistent profit: avg_netprofit_3y > 0 and profit_3y_cagr > 0
    if row.get('avg_netprofit_3y') and row.get('avg_netprofit_3y') > 0:
        score += 25
    if row.get('profit_3y_cagr') and row.get('profit_3y_cagr') > 0:
        score += 15

    # 2) ROE
    roe = row.get('roe')
    if roe is not None:
        if roe >= 0.18:
            score += 20
        elif roe >= 0.12:
            score += 10

    # 3) Debt to equity small
    de = row.get('de_ratio')
    if de is not None:
        if de <= 0.5:
            score += 15
        elif de <= 1.0:
            score += 5

    # 4) Cashflow positive
    cf = row.get('cashflow_operating_last')
    if cf is not None and cf > 0:
        score += 10

    # 5) Valuation (PE) moderation
    pe = row.get('pe_ratio')
    if pe is not None:
        if pe <= 20:
            score += 10
        elif pe <= 30:
            score += 5

    # 6) Stability: beta
    beta = row.get('beta')
    if beta is not None:
        if beta <= 1.0:
            score += 10
        elif beta <= 1.5:
            score += 5

    # 7) Market cap preference (large caps safer)
    mc = row.get('market_cap')
    if mc is not None:
        # use rupee scale; consider > 20000cr (200000000000) as large
        if mc >= 200000000000:
            score += 10
        elif mc >= 50000000000:
            score += 5

    return score  # 0.. ~100

def suggest_stocks(capital, target, years, df, min_cred=50, risk_level="medium"):
    required_cagr = (target / capital) ** (1 / years) - 1
    df = df.copy()
    # compute credibility
    df['credibility'] = df.apply(lambda r: score_credibility(r), axis=1)

    # filter by minimal credibility and positive CAGR
    candidates = df[(df['cagr_5y'].notnull()) & (df['cagr_5y'] >= required_cagr) & (df['credibility'] >= min_cred)]

    # risk filter adjusts PE/beta tolerance
    if risk_level.lower() == "low":
        candidates = candidates[(candidates['pe_ratio'] <= 25) & (candidates['beta'] <= 1.0)]
    elif risk_level.lower() == "medium":
        candidates = candidates[(candidates['pe_ratio'] <= 40) & (candidates['beta'] <= 1.5)]
    else:
        # high risk: allow higher PE and beta but still require credibility
        candidates = candidates[(candidates['pe_ratio'].isnull() | (candidates['pe_ratio'] <= 80))]

    # sort by credibility then cagr
    candidates = candidates.sort_values(by=['credibility', 'cagr_5y'], ascending=False)

    # prepare top 10 summary
    out = []
    for _, r in candidates.head(10).iterrows():
        out.append({
            "symbol": r.get('symbol'),
            "company": r.get('company'),
            "market_cap": r.get('market_cap'),
            "cagr_5y": r.get('cagr_5y'),
            "pe_ratio": r.get('pe_ratio'),
            "beta": r.get('beta'),
            "credibility": int(r.get('credibility', 0)),
            "roe": r.get('roe'),
            "de_ratio": r.get('de_ratio'),
            "profit_3y_cagr": r.get('profit_3y_cagr'),
            "avg_netprofit_3y": r.get('avg_netprofit_3y')
        })
    return {"required_cagr": round(required_cagr,4), "results": out}
