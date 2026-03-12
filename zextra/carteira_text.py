import yfinance as yf
import pandas as pd
from datetime import date

# List of tickers
tickers = ['BBAS3.SA']

# Set start date and end date (today)
start_date = '2005-07-29'
end_date = date.today().strftime('%Y-%m-%d')

# Download data
data = yf.download(
    tickers=tickers,
    start=start_date,
    end=end_date,
    interval='1wk',
    group_by='ticker',
    auto_adjust=False 
)

# Prepare an empty list to store per-ticker data
frames = []

# Loop through each ticker and extract daily adjusted close prices
for ticker in tickers:
    if not data[ticker].empty:
        df = data[ticker].copy()
        df['Ticker'] = ticker
        df = df[['Ticker', 'Open', 'High', 'Low', 'Close', 'Adj Close', 'Volume']]
        df.index.name = 'Date'
        df.reset_index(inplace=True)
        frames.append(df)

# Concatenate all ticker data
final_df = pd.concat(frames)

# Save to CSV and Excel
final_df.to_csv('historical_prices.csv', index=False)
final_df.to_excel('historical_prices.xlsx', index=False, engine='openpyxl')

# After your DataFrame is ready (final_df):
for col in ['Open', 'High', 'Low', 'Close', 'Adj Close']:
    final_df[col] = final_df[col].astype(float).map(lambda x: f"{x:.2f}".replace('.', ','))

# Save as Excel and CSV (no auto-formatting errors)
final_df.to_excel("precos_corrigidos.xlsx", index=False, engine='openpyxl')
final_df.to_csv("precos_corrigidos.csv", index=False, sep=';', encoding='utf-8-sig')


print("Saved 'historical_prices.csv' and 'historical_prices.xlsx'")

