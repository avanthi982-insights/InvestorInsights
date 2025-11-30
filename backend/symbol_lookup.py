import pandas as pd
from fuzzywuzzy import process

# Load NSE CSV once when the server starts
df = pd.read_csv("EQUITY_L.csv")  # Download manually once or via fetch_nse_list.py
df['YahooSymbol'] = df['SYMBOL'].astype(str) + ".NS"

symbol_map = {}
for _, row in df.iterrows():
    symbol_map[row['SYMBOL'].lower()] = row['YahooSymbol']
    symbol_map[row['NAME OF COMPANY'].lower()] = row['YahooSymbol']

def find_symbol(user_input: str):
    user_input = user_input.lower().strip()
    if user_input in symbol_map:
        return symbol_map[user_input]

    match, score = process.extractOne(user_input, symbol_map.keys())
    if score > 60:
        return symbol_map[match]

    return None
