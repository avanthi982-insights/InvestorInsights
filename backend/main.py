from fastapi import FastAPI, HTTPException, Query
import pandas as pd
import math
import yfinance as yf
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os
from datetime import datetime, timedelta

app = FastAPI(title="Investor Helper API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # dev: allow all; restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(ROOT_DIR)
FRONTEND_PATH = os.path.join(PROJECT_DIR, "frontend")

print("FASTAPI looking for frontend at:", FRONTEND_PATH)
try:
    app.mount("/frontend", StaticFiles(directory=FRONTEND_PATH), name="frontend")
except Exception as e:
    print("Could not mount frontend:", e)

# ---------------------------
# Load stock data once
# ---------------------------
CSV_PATH = os.path.join(ROOT_DIR, "nse_stock_data.csv")
if not os.path.exists(CSV_PATH):
    raise FileNotFoundError(f"Missing {CSV_PATH}")
df = pd.read_csv(CSV_PATH)
df.fillna(value=pd.NA, inplace=True)

# ---------------------------
# Helpers
# ---------------------------
def sanitize_for_json(row: dict) -> dict:
    """Convert NaN/inf floats to None and round others to 4 decimals."""
    sanitized = {}
    for k, v in row.items():
        if isinstance(v, float):
            if math.isnan(v) or math.isinf(v):
                sanitized[k] = None
            else:
                sanitized[k] = round(v, 4)
        else:
            sanitized[k] = v
    return sanitized

def find_stock(symbol_or_name: str):
    """Find stock row by exact symbol (with .NS) or partial company name."""
    key = symbol_or_name.upper().strip()
    if not key.endswith(".NS"):
        key += ".NS"
    row = df.loc[df["symbol"] == key]
    if row.empty:
        # fallback partial company match (case-insensitive)
        row = df[df["company"].str.lower().str.contains(symbol_or_name.lower(), na=False)]
    if row.empty:
        return None
    return row.iloc[0].to_dict()

def score_credibility_map(row: dict) -> int:
    """Same credibility logic used earlier; defensive to missing values."""
    score = 0
    try:
        avg_netprofit = row.get("avg_netprofit_3y")
        score += 25 if (avg_netprofit is not None and avg_netprofit > 0) else 10

        profit_3y_cagr = row.get("profit_3y_cagr")
        score += 15 if (profit_3y_cagr is not None and profit_3y_cagr > 0) else 5

        roe = row.get("roe")
        if roe is not None:
            if roe >= 0.18: score += 20
            elif roe >= 0.12: score += 10
        else:
            score += 5

        de = row.get("de_ratio")
        if de is not None:
            if de <= 0.5: score += 15
            elif de <= 1.0: score += 5
        else:
            score += 3

        cf = row.get("cashflow_operating_last")
        score += 10 if (cf is not None and cf > 0) else 2

        pe = row.get("pe_ratio")
        if pe is not None:
            if pe <= 20: score += 10
            elif pe <= 30: score += 5
        else:
            score += 2

        beta = row.get("beta")
        if beta is not None:
            if beta <= 1.0: score += 10
            elif beta <= 1.5: score += 5
        else:
            score += 2

        mc = row.get("market_cap")
        if mc is not None:
            if mc >= 200_000_000_000: score += 10
            elif mc >= 50_000_000_000: score += 5
        else:
            score += 3
    except Exception:
        return 0
    return int(score)

def get_closest_prev_price(symbol: str, date_str: str, lookback_days: int = 30):
    """
    Return (price, date_used) for the closest trading day on or before date_str.
    If no data found in window, returns (None, None).
    """
    try:
        target = datetime.strptime(date_str, "%Y-%m-%d")
    except Exception:
        return (None, None)

    start = target - timedelta(days=lookback_days)
    end = target + timedelta(days=1)  # include target date in yf range
    try:
        hist = yf.download(symbol, start=start.strftime("%Y-%m-%d"), end=end.strftime("%Y-%m-%d"), progress=False)
        if hist is None or hist.empty:
            return (None, None)
        hist = hist.sort_index()
        chosen = None
        for idx in reversed(hist.index):
            if idx.date() <= target.date():
                chosen = idx
                break
        if chosen is None:
            chosen = hist.index[0]
        price = float(hist.loc[chosen]["Close"])
        return (round(price, 4), chosen.date().isoformat())
    except Exception as e:
        print("price lookup error:", e)
        return (None, None)

# ---------------------------
# Endpoints
# ---------------------------

@app.get("/stock/{name}")
def get_stock(name: str):
    """Return stock info with realtime price, PE, beta and CSV metrics."""
    stock = find_stock(name)
    if not stock:
        raise HTTPException(status_code=404, detail="Stock not found")
    # try to augment from yfinance, but keep CSV metrics
    try:
        info = yf.Ticker(stock["symbol"]).info
        stock["current_price"] = info.get("currentPrice", stock.get("current_price"))
        stock["pe_ratio"] = info.get("trailingPE", stock.get("pe_ratio"))
        stock["beta"] = info.get("beta", stock.get("beta"))
    except Exception:
        pass

    # ensure expected fields exist so frontend doesn't KeyError
    if "profit_3y_cagr" not in stock:
        stock["profit_3y_cagr"] = None
    stock["credibility"] = score_credibility_map(stock)
    return sanitize_for_json(stock)

@app.get("/portfolio")
def get_portfolio(
    name: str = Query(...),
    qty: int = Query(...),
    buy_date: str = Query(...)
):
    """
    Returns portfolio: buy_price_auto, current_price, total_invested, current_value, profit_loss, cagr_since_buy
    Query params: name (symbol or company), qty (int), buy_date (YYYY-MM-DD)
    """
    stock = find_stock(name)
    if not stock:
        raise HTTPException(status_code=404, detail="Stock not found")

    # validate buy_date
    try:
        buy_dt = datetime.strptime(buy_date, "%Y-%m-%d")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid buy_date format. Use YYYY-MM-DD")

    # get buy price using robust function
    buy_price, date_used = get_closest_prev_price(stock["symbol"], buy_date)
    if buy_price is None:
        # fallback to CSV current_price or 0
        buy_price = stock.get("current_price", 0)
        date_used = buy_date

    # current price from yfinance (fallback to CSV)
    try:
        info = yf.Ticker(stock["symbol"]).info
        current_price = info.get("currentPrice", stock.get("current_price", 0))
    except Exception:
        current_price = stock.get("current_price", 0)

    total_invested = buy_price * qty
    current_value = current_price * qty
    profit_loss = current_value - total_invested

    days_held = max((datetime.now() - buy_dt).days, 0)
    years_held = max(days_held / 365.0, 0.000001)
    cagr_since_buy = None
    try:
        if total_invested > 0 and days_held > 0:
            cagr_since_buy = (current_value / total_invested) ** (1 / years_held) - 1
    except Exception:
        cagr_since_buy = None

    # include profit_3y_cagr from CSV if present (prevents KeyError)
    profit_3y_cagr = stock.get("profit_3y_cagr", None)

    result = {
        "symbol": stock["symbol"],
        "company": stock["company"],
        "buy_price_auto": buy_price,
        "buy_price_date_used": date_used,
        "qty": qty,
        "buy_date": buy_date,
        "total_invested": total_invested,
        "current_price": current_price,
        "current_value": current_value,
        "profit_loss": profit_loss,
        "cagr_since_buy": round(cagr_since_buy, 6) if cagr_since_buy is not None else None,
        "profit_3y_cagr": profit_3y_cagr
    }

    return sanitize_for_json(result)

@app.get("/suggest")
def suggest_stocks(
    amount: float = 100000,
    expected: float = 200000,
    years: float = 5,
    risk: str = "medium",
    top_n: int = 10
):
    df_copy = df.copy()
    # ensure numeric columns exist
    numeric_cols = [
        "cagr_5y","pe_ratio","beta","profit_3y_cagr","avg_netprofit_3y",
        "roe","de_ratio","cashflow_operating_last","market_cap"
    ]
    for col in numeric_cols:
        if col not in df_copy.columns:
            df_copy[col] = 0
        else:
            df_copy[col] = pd.to_numeric(df_copy[col], errors="coerce").fillna(0)

    df_copy["credibility"] = df_copy.apply(lambda r: score_credibility_map(r), axis=1)
    df_copy = df_copy[df_copy["credibility"] >= 30]

    r = risk.lower()
    if r == "low":
        df_copy = df_copy[df_copy["beta"] <= 0.8]
    elif r == "medium":
        df_copy = df_copy[(df_copy["beta"] > 0.8) & (df_copy["beta"] <= 1.2)]
    elif r == "high":
        df_copy = df_copy[df_copy["beta"] > 1.2]

    def can_achieve(row):
        try:
            c = row.get("cagr_5y", 0)
            fv = amount * ((1 + c) ** years)
            return fv >= expected
        except Exception:
            return False

    df_copy = df_copy[df_copy.apply(can_achieve, axis=1)]

    if not df_copy.empty:
        df_copy = df_copy.sort_values(by="credibility", ascending=False).head(top_n)
    else:
        df_copy = pd.DataFrame()

    results = [sanitize_for_json(r) for _, r in df_copy.iterrows()]
    return {"results": results, "count": len(results)}

@app.get("/autocomplete")
def autocomplete(q: str):
    q_lower = q.lower()
    df_match = df[df["company"].str.lower().str.contains(q_lower, na=False) | df["symbol"].str.lower().str.contains(q_lower, na=False)]
    suggestions = df_match[["symbol","company"]].head(10).to_dict(orient="records")
    return {"results": suggestions}

@app.get("/price/{symbol}/{date}")
def price_lookup(symbol: str, date: str):
    sym = symbol.upper().strip()
    if not sym.endswith(".NS"):
        sym_ns = sym + ".NS"
    else:
        sym_ns = sym
    price, date_used = get_closest_prev_price(sym, date)
    if price is None:
        price, date_used = get_closest_prev_price(sym_ns, date)
    return {"symbol": sym_ns, "price": price, "date_used": date_used}

@app.get("/info")
def get_info():
    return {
        "description": "Parameter explanations, formulas and credibility scoring used by the app.",
        "parameters": {
            "cagr_5y": "5-year CAGR of price (from CSV) — formula: (end/start)^(1/5)-1",
            "pe_ratio": "Price / Earnings (trailing PE)",
            "beta": "Volatility vs market (1.0 = market)",
            "profit_3y_cagr": "Profit 3-year CAGR",
            "avg_netprofit_3y": "Average net profit over 3 years",
            "roe": "Return on Equity",
            "de_ratio": "Debt / Equity",
            "cashflow_operating_last": "Operating cashflow (last reported)",
            "market_cap": "Market capitalization"
        },
        "formulas": {
            "CAGR": "CAGR = (FinalValue / InitialValue)^(1/Years) - 1",
            "Total Invested": "buy_price * qty",
            "Current Value": "current_price * qty",
            "Profit/Loss": "current_value - total_invested"
        },
        "credibility_scoring": {
            "explanation": "Score out of 100 composed of several buckets.",
            "buckets": {
                "avg_netprofit_3y > 0": 25,
                "profit_3y_cagr > 0": 15,
                "roe >= 18%": 20,
                "roe >= 12%": 10,
                "de_ratio <= 0.5": 15,
                "de_ratio <= 1.0": 5,
                "cashflow_operating_last > 0": 10,
                "pe_ratio <= 20": 10,
                "pe_ratio <= 30": 5,
                "beta <= 1.0": 10,
                "beta <= 1.5": 5,
                "market_cap >= 200_000_000_000": 10,
                "market_cap >= 50_000_000_000": 5
            }
        }
    }
