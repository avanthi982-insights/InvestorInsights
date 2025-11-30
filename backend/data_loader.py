# data_loader.py
import pandas as pd

def load_full_data(path="nse_stock_data_full.csv"):
    df = pd.read_csv(path)
    # normalize names
    df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")
    # ensure types
    numeric_cols = ['market_cap','cagr_5y','pe_ratio','beta','revenue_3y_cagr',
                    'profit_3y_cagr','avg_netprofit_3y','roe','de_ratio','cashflow_operating_last']
    for c in numeric_cols:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce')
    # lower company for fuzzy matching
    if 'company' in df.columns:
        df['company_lower'] = df['company'].astype(str).str.lower()
    if 'symbol' in df.columns:
        df['symbol_lower'] = df['symbol'].astype(str).str.lower()
    return df
