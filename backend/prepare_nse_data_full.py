# prepare_nse_data_full.py
import yfinance as yf
import pandas as pd
import time
from math import ceil
from datetime import datetime

# config
BATCH_SIZE = 50
SLEEP_BETWEEN_BATCHES = 15
SLEEP_BETWEEN_INFO = 0.25
MAX_INFO_RETRIES = 5

def safe_get(d, key):
    try:
        return d.get(key)
    except:
        return None

def compute_growth(values):
    # values: list of floats in chronological order [oldest,...,latest]
    try:
        if len(values) < 2:
            return None
        start = values[0]
        end = values[-1]
        years = len(values) - 1
        if start and start > 0 and end and end > 0:
            return (end / start) ** (1.0 / years) - 1
    except:
        return None
    return None

def extract_annual_series(df_annual, field_candidates):
    # df_annual: DataFrame returned by yfinance (columns = years), index = items
    # field_candidates: ordered list of possible row names to look for
    for key in field_candidates:
        for idx in df_annual.index:
            if key.lower() in str(idx).lower():
                try:
                    series = df_annual.loc[idx].dropna().tolist()  # oldest->latest
                    # ensure list sorted oldest->latest
                    return series[::-1] if len(series) > 1 else series
                except:
                    continue
    return []

def safe_div(a, b):
    try:
        return a / b if b and b != 0 else None
    except:
        return None

def main():
    nse_df = pd.read_csv("EQUITY_L.csv")
    nse_df['YahooSymbol'] = nse_df['SYMBOL'].astype(str) + ".NS"
    tickers = nse_df['YahooSymbol'].tolist()
    company_names = dict(zip(nse_df['YahooSymbol'], nse_df['NAME OF COMPANY']))

    all_rows = []
    failed = []

    for i in range(0, len(tickers), BATCH_SIZE):
        batch = tickers[i:i+BATCH_SIZE]
        print(f"Batch {i//BATCH_SIZE +1} / {ceil(len(tickers)/BATCH_SIZE)}: {len(batch)} tickers")
        # batch history for CAGR if needed (but we already have nse_stock_data.csv possibly)
        success = False
        while not success:
            try:
                hist = yf.download(batch, period="5y")['Close']
                success = True
            except Exception as e:
                print("Batch history error:", e)
                time.sleep(30)

        for symbol in batch:
            try:
                # price series (may be a Series if single ticker batch returned)
                try:
                    series = hist[symbol].dropna()
                except Exception:
                    # sometimes data returned differently, try obtaining single ticker
                    series = yf.Ticker(symbol).history(period="5y")['Close'].dropna()

                if series.empty or len(series) < 10:
                    print(f"Skipping {symbol} (no price data)")
                    failed.append(symbol)
                    continue

                start_price = float(series.iloc[0])
                end_price = float(series.iloc[-1])
                cagr_5y = (end_price / start_price) ** (1/5) - 1

                # Now fetch info + financials (with retries)
                retries = 0
                info = None
                while retries < MAX_INFO_RETRIES:
                    try:
                        tk = yf.Ticker(symbol)
                        info = tk.info or {}
                        break
                    except Exception as e:
                        retries += 1
                        print(f"{symbol} info fetch failed ({retries}/{MAX_INFO_RETRIES}): {e}")
                        time.sleep(30)
                if info is None:
                    failed.append(symbol)
                    continue

                pe_ratio = safe_get(info, "trailingPE")
                beta = safe_get(info, "beta") or 1.0
                market_cap = safe_get(info, "marketCap")
                ipo_year = None
                try:
                    if safe_get(info, "firstTradeDateEpochUtc"):
                        ipo_year = datetime.utcfromtimestamp(info.get("firstTradeDateEpochUtc")).year
                except:
                    ipo_year = None

                # financial statements (annual)
                tk = yf.Ticker(symbol)
                fin = {}
                try:
                    # financials: income statement (columns: years descending)
                    fin['financials'] = tk.financials
                    fin['balance_sheet'] = tk.balance_sheet
                    fin['cashflow'] = tk.cashflow
                except Exception:
                    fin['financials'] = pd.DataFrame()
                    fin['balance_sheet'] = pd.DataFrame()
                    fin['cashflow'] = pd.DataFrame()

                # Extract revenue series (try common row names)
                revenue_candidates = ["Total Revenue", "Revenue", "Net Revenue", "TotalOperatingIncome", "Total operating income"]
                revenue_series = extract_annual_series(fin['financials'], revenue_candidates)

                # Extract net income / profit series
                profit_candidates = ["Net Income", "NetIncome", "Net Income Available to Common Stockholders", "Profit for the Year", "Net Profit"]
                profit_series = extract_annual_series(fin['financials'], profit_candidates)

                # Equity from balance_sheet
                equity_candidates = ["Total Stockholders' Equity", "Total Shareholders' Equity", "Total Equity", "Stockholders Equity"]
                equity_series = extract_annual_series(fin['balance_sheet'], equity_candidates)

                # Debt: total liabilities or long term debt
                debt_candidates = ["Total Liab", "Total liabilities", "Long Term Debt", "Total Debt"]
                debt_series = extract_annual_series(fin['balance_sheet'], debt_candidates)

                # Cashflow operating
                cf_candidates = ["Total Cash From Operating Activities", "Operating Cash Flow", "Total cash from operating activities"]
                cf_series = extract_annual_series(fin['cashflow'], cf_candidates)

                # Compute 3-year revenue/profit growth (use last 3 annual numbers if available)
                rev_3y_growth = None
                profit_3y_growth = None
                avg_net_profit_3y = None
                if len(revenue_series) >= 3:
                    last3 = revenue_series[-3:]
                    rev_3y_growth = compute_growth(last3)
                if len(profit_series) >= 3:
                    last3p = profit_series[-3:]
                    profit_3y_growth = compute_growth(last3p)
                    try:
                        avg_net_profit_3y = float(sum(last3p) / len(last3p))
                    except:
                        avg_net_profit_3y = None

                # ROE compute (last year net profit / last year equity)
                roe = None
                if profit_series and equity_series:
                    try:
                        last_profit = profit_series[-1]
                        last_equity = equity_series[-1]
                        roe = safe_div(last_profit, last_equity)
                    except:
                        roe = None

                # Debt-to-equity (last year)
                debt_to_equity = None
                if debt_series and equity_series:
                    try:
                        debt_to_equity = safe_div(debt_series[-1], equity_series[-1])
                    except:
                        debt_to_equity = None

                # Operating cashflow last
                operating_cf_last = cf_series[-1] if cf_series else None

                # Last annual revenue/netprofit
                last_annual_revenue = revenue_series[-1] if revenue_series else None
                last_annual_netprofit = profit_series[-1] if profit_series else None

                all_rows.append({
                    "symbol": symbol,
                    "company": company_names.get(symbol, ""),
                    "market_cap": market_cap,
                    "ipo_year": ipo_year,
                    "cagr_5y": round(cagr_5y, 4),
                    "pe_ratio": pe_ratio,
                    "beta": beta,
                    "revenue_3y_cagr": round(rev_3y_growth, 4) if rev_3y_growth is not None else None,
                    "profit_3y_cagr": round(profit_3y_growth, 4) if profit_3y_growth is not None else None,
                    "avg_netprofit_3y": round(avg_net_profit_3y, 2) if avg_net_profit_3y is not None else None,
                    "roe": round(roe, 4) if roe is not None else None,
                    "de_ratio": round(debt_to_equity, 4) if debt_to_equity is not None else None,
                    "cashflow_operating_last": round(operating_cf_last, 2) if operating_cf_last is not None else None,
                    "last_annual_revenue": round(last_annual_revenue, 2) if last_annual_revenue is not None else None,
                    "last_annual_netprofit": round(last_annual_netprofit, 2) if last_annual_netprofit is not None else None,
                })

                time.sleep(SLEEP_BETWEEN_INFO)

            except Exception as e:
                print(f"Skipped {symbol} due to error: {e}")
                failed.append(symbol)
                continue

        time.sleep(SLEEP_BETWEEN_BATCHES)

    df_out = pd.DataFrame(all_rows)
    df_out.to_csv("nse_stock_data_full.csv", index=False)
    print(f"Saved nse_stock_data_full.csv with {len(df_out)} rows")
    if failed:
        pd.DataFrame({"failed": failed}).to_csv("failed_tickers_full.csv", index=False)
        print(f"Saved failed_tickers_full.csv with {len(failed)} items")

if __name__ == "__main__":
    main()
