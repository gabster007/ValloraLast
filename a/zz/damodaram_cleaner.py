import pandas as pd
import os

# Define the target directory
target_dir = r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\a\zz\zDamodaram"

# Create the directory if it doesn't exist
os.makedirs(target_dir, exist_ok=True)

# Read the Excel file
file_path = r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\a\zz\histretSP.xls"

try:
    # --- Debug Raw Sheets ---
    for sheet in ['Moody\'s Rates', 'Gold Prices', 'Home Prices', 'Home Prices (Raw Data)', 'Inflation Rate', 'T. Bill rates']:
        if sheet == 'Home Prices (Raw Data)':
            raw_df = pd.read_excel(file_path, sheet_name=sheet, usecols='A:G', nrows=12, header=None)
        elif sheet == 'Moody\'s Rates':
            raw_df = pd.read_excel(file_path, sheet_name=sheet, usecols='A:B,I:J', nrows=15, header=None)
        else:
            raw_df = pd.read_excel(file_path, sheet_name=sheet, usecols='A:B', nrows=15, header=None)
        print(f"\nRaw {sheet} Sheet (first {len(raw_df)} rows):")
        print(raw_df)

    # --- Moody's Rates ---
    sheet_name = 'Moody\'s Rates'
    aaa_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='A,B', skiprows=10, header=0)
    baa_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='I,J', skiprows=10, header=0)
    aaa_df.columns = ['Year', 'AAA']
    baa_df.columns = ['Year', 'BAA']
    print("\nMoody\'s AAA Raw Data (first 10 rows):")
    print(aaa_df.head(10))
    print("\nMoody\'s BAA Raw Data (first 10 rows):")
    print(baa_df.head(10))
    aaa_df['AAA'] = aaa_df['AAA'].astype(str).str.replace(',', '.').astype(float)
    baa_df['BAA'] = baa_df['BAA'].astype(str).str.replace(',', '.').astype(float)
    aaa_df['observation_date'] = pd.to_datetime(aaa_df['Year'], errors='coerce')
    baa_df['observation_date'] = pd.to_datetime(baa_df['Year'], errors='coerce')
    if aaa_df['observation_date'].isna().any():
        print("\nWarning: Invalid dates in AAA. Problematic rows:")
        print(aaa_df[aaa_df['observation_date'].isna()][['Year', 'AAA']])
    if baa_df['observation_date'].isna().any():
        print("\nWarning: Invalid dates in BAA. Problematic rows:")
        print(baa_df[baa_df['observation_date'].isna()][['Year', 'BAA']])
    moody_df = pd.merge(aaa_df[['observation_date', 'AAA']], baa_df[['observation_date', 'BAA']], on='observation_date', how='inner')
    moody_df['observation_date'] = moody_df['observation_date'].dt.strftime('%Y-%m-%d')
    print("\nMoody\'s Rates DataFrame (cleaned):")
    print(moody_df.head(10))
    if not moody_df['observation_date'].isna().all():
        print("Moody\'s Years Range:", moody_df['observation_date'].str[:4].astype(int).min(), "to", moody_df['observation_date'].str[:4].astype(int).max())
    else:
        print("\nWarning: No valid dates in Moody\'s Rates DataFrame.")
    moody_df.to_csv(os.path.join(target_dir, "Moody's Seasoned Corporate Bond Yield Data.csv"), index=False)

    # --- Gold Prices ---
    sheet_name = 'Gold Prices'
    gold_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='A,B', skiprows=1, header=None, names=['Year', 'Price per oz'])
    gold_df['Price per oz'] = gold_df['Price per oz'].astype(float)
    gold_df['Year'] = pd.to_numeric(gold_df['Year'], errors='coerce').astype('Int64')
    gold_df = gold_df.dropna(subset=['Year'])
    print("\nGold Prices DataFrame (cleaned):")
    print(gold_df.head(10))
    print("Gold Years range:", gold_df['Year'].min(), "to", gold_df['Year'].max())

    # --- Home Prices ---
    sheet_name = 'Home Prices'
    home_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='A,B', skiprows=2, header=None, names=['Year', 'Home Price'])
    home_df['Home Price'] = home_df['Home Price'].astype(float)
    home_df['Year'] = pd.to_numeric(home_df['Year'], errors='coerce').astype('Int64')
    home_df = home_df.dropna(subset=['Year'])
    print("\nHome Prices DataFrame (cleaned):")
    print(home_df.head(10))
    print("Home Years range:", home_df['Year'].min(), "to", home_df['Year'].max())

    # --- Combine Gold and Home Prices ---
    combined_df = pd.merge(gold_df, home_df, on='Year', how='inner')
    combined_df = combined_df.sort_values('Year')
    combined_df = combined_df[['Year', 'Price per oz', 'Home Price']]
    if combined_df['Year'].min() > 1927:
        print("\nWarning: Data starts after 1927 in inner join.")
    combined_df.to_csv(os.path.join(target_dir, "Gold and Home Prices.csv"), index=False)
    print("\nCombined Gold and Home Prices DataFrame:")
    print(combined_df.head())

    # --- Home Prices (Raw Data): Shiller ---
    sheet_name = 'Home Prices (Raw Data)'
    shiller_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='A:C', skiprows=8, header=0)
    shiller_df.columns = ['Year', 'Value', 'Chg per Year']
    shiller_df['Value'] = shiller_df['Value'].astype(str).str.replace(',', '.').astype(float)
    shiller_df['Chg per Year'] = shiller_df['Chg per Year'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float).fillna(0)
    shiller_df['Year'] = pd.to_numeric(shiller_df['Year'], errors='coerce').astype('Int64')
    shiller_df = shiller_df.dropna(subset=['Year'])
    print("\nShiller Home Prices DataFrame (cleaned):")
    print(shiller_df.head(10))
    print("Shiller Years Range:", shiller_df['Year'].min(), "to", shiller_df['Year'].max())
    shiller_df.to_csv(os.path.join(target_dir, "Home Prices (Shiller).csv"), index=False)

    # --- Home Prices (Raw Data): Case-Shiller ---
    case_shiller_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='F:G', skiprows=10, header=0)
    case_shiller_df.columns = ['observation_date', 'CSUSHPINSA']
    case_shiller_df['CSUSHPINSA'] = case_shiller_df['CSUSHPINSA'].astype(str).str.replace(',', '.').astype(float)
    case_shiller_df['observation_date'] = pd.to_datetime(case_shiller_df['observation_date'], errors='coerce')
    case_shiller_df = case_shiller_df.dropna(subset=['observation_date'])
    case_shiller_df['observation_date'] = case_shiller_df['observation_date'].dt.strftime('%Y-%m-%d')
    print("\nCase-Shiller DataFrame (cleaned):")
    print(case_shiller_df.head(10))
    print("Case-Shiller Years Range:", case_shiller_df['observation_date'].str[:4].astype(int).min(), "to", case_shiller_df['observation_date'].str[:4].astype(int).max())
    case_shiller_df.to_csv(os.path.join(target_dir, "Home Prices (Case-Shiller).csv"), index=False)

    # --- Inflation Rate ---
    sheet_name = 'Inflation Rate'
    inflation_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='A:B', skiprows=10, header=0)
    inflation_df.columns = ['Year', 'CPIAUCNS']
    print("\nInflation Rate Raw Years (first 20 rows):")
    print(inflation_df[['Year', 'CPIAUCNS']].head(20))
    inflation_df['CPIAUCNS'] = inflation_df['CPIAUCNS'].astype(str).str.replace(',', '.').astype(float)
    inflation_df['observation_date'] = pd.to_datetime(inflation_df['Year'].astype(str) + '-01-01', format='%Y-%m-%d', errors='coerce')
    if inflation_df['observation_date'].isna().any():
        print("\nWarning: Invalid years found in Inflation Rate. Problematic rows:")
        print(inflation_df[inflation_df['observation_date'].isna()][['Year', 'CPIAUCNS']])
    inflation_df = inflation_df.dropna(subset=['observation_date'])
    inflation_df['observation_date'] = inflation_df['observation_date'].dt.strftime('%Y-%m-%d')
    inflation_df = inflation_df[['observation_date', 'CPIAUCNS']]
    print("\nInflation Rate DataFrame (cleaned):")
    print(inflation_df.head(10))
    print("Inflation Years Range:", inflation_df['observation_date'].str[:4].astype(int).min(), "to", inflation_df['observation_date'].str[:4].astype(int).max())
    inflation_df.to_csv(os.path.join(target_dir, "Inflation Rate.csv"), index=False)

    # --- T. Bill Rates ---
    sheet_name = 'T. Bill rates'
    t_bill_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='A:B', skiprows=10, header=0)
    t_bill_df.columns = ['observation_date', 'TB3MS']
    print("\nT. Bill Rates Raw Data (first 20 rows):")
    print(t_bill_df[['observation_date', 'TB3MS']].head(20))
    t_bill_df['TB3MS'] = t_bill_df['TB3MS'].astype(str).str.replace(',', '.').astype(float)
    t_bill_df['observation_date'] = pd.to_datetime(t_bill_df['observation_date'], errors='coerce')
    if t_bill_df['observation_date'].isna().any():
        print("\nWarning: Invalid dates in T. Bill Rates. Problematic rows:")
        print(t_bill_df[t_bill_df['observation_date'].isna()][['observation_date', 'TB3MS']])
    t_bill_df = t_bill_df.dropna(subset=['observation_date'])
    t_bill_df['observation_date'] = t_bill_df['observation_date'].dt.strftime('%Y-%m-%d')
    print("\nT. Bill Rates DataFrame (cleaned):")
    print(t_bill_df.head(10))
    print("T. Bill Years Range:", t_bill_df['observation_date'].str[:4].astype(int).min(), "to", t_bill_df['observation_date'].str[:4].astype(int).max())
    t_bill_df.to_csv(os.path.join(target_dir, "T. Bill Rates.csv"), index=False)

    # --- T. Bond yield & return ---
    sheet_name = 'T. Bond yield & return'
    bond_yield_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='A:C', skiprows=6, header=0)
    bond_yield_df.columns = ['Year', 'T.Bond rate', 'Return on bond']
    print("\n T. Bond yield & return (first 20 rows):")
    print(bond_yield_df[['Year', 'T.Bond rate', 'Return on bond']].head(20))
    bond_yield_df['T.Bond rate'] = bond_yield_df['T.Bond rate'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    bond_yield_df['Return on bond'] = bond_yield_df['Return on bond'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    bond_yield_df['Year'] = pd.to_numeric(bond_yield_df['Year'], errors='coerce').astype('Int64')
    bond_yield_df = bond_yield_df.dropna(subset=['Year'])
    bond_yield_df['Year'] = pd.to_datetime(bond_yield_df['Year'].astype(str) + '-01-01', errors='coerce')
    if bond_yield_df['Year'].isna().any():
        print("\nWarning: Invalid dates in T. Bond yield & return. Problematic rows:")
        print(bond_yield_df[bond_yield_df['Year'].isna()][['Year', 'T.Bond rate', 'Return on bond']])
    bond_yield_df = bond_yield_df.dropna(subset=['Year'])
    bond_yield_df['Year'] = bond_yield_df['Year'].dt.strftime('%Y-%m-%d')
    print("\n T. Bond yield & return DataFrame (cleaned):")
    print(bond_yield_df.head(10))
    print("T. Bond yield & return:", bond_yield_df['Year'].str[:4].astype(int).min(), "to", bond_yield_df['Year'].str[:4].astype(int).max())
    bond_yield_df.to_csv(os.path.join(target_dir, "T. Bond yield & return.csv"), index=False)

    # --- Small Cap ---
    sheet_name = 'Small Cap'
    small_cap_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='A:B', skiprows=0, header=0)
    small_cap_df.columns = ['Year', 'Return']
    print("\n Small Cap (first 20 rows):")
    print(small_cap_df[['Year', 'Return']].head(20))
    small_cap_df['Return'] = small_cap_df['Return'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    small_cap_df['Year'] = pd.to_numeric(small_cap_df['Year'], errors='coerce').astype('Int64')
    small_cap_df = small_cap_df.dropna(subset=['Year'])
    small_cap_df['Year'] = pd.to_datetime(small_cap_df['Year'].astype(str) + '-01-01', errors='coerce')
    if small_cap_df['Year'].isna().any():
        print("\nWarning: Invalid dates in Small Cap. Problematic rows:")
        print(small_cap_df[small_cap_df['Year'].isna()][['Year', 'Return']])
    small_cap_df = small_cap_df.dropna(subset=['Year'])
    small_cap_df['Year'] = small_cap_df['Year'].dt.strftime('%Y-%m-%d')
    print("\n Small Cap DataFrame (cleaned):")
    print(small_cap_df.head(10))
    print("Small Cap:", small_cap_df['Year'].str[:4].astype(int).min(), "to", small_cap_df['Year'].str[:4].astype(int).max())
    small_cap_df.to_csv(os.path.join(target_dir, "Small Cap.csv"), index=False)

    # --- S&P 500 & Raw Data ---
    sheet_name = 'S&P 500 & Raw Data'
    sandp_df = pd.read_excel(file_path, sheet_name=sheet_name, usecols='A:K', skiprows=1, header=0)
    sandp_df.columns = ['Year', 'S&P 500', 'Dividends', 'Dividend Yield', 'T.Bond rate', 'Return on bond', 'Aaa Bond Rate', 'Return on Aaa', 'Baa Bond Rate', 'Return on Baa', 'Returns on Real Estate']
    print("\n S&P 500 & Raw Data (first 20 rows):")
    print(sandp_df[['Year', 'S&P 500', 'Dividends', 'Dividend Yield', 'T.Bond rate', 'Return on bond', 'Aaa Bond Rate', 'Return on Aaa', 'Baa Bond Rate', 'Return on Baa', 'Returns on Real Estate']].head(20))

    sandp_df['S&P 500'] = sandp_df['S&P 500'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    sandp_df['Dividends'] = sandp_df['Dividends'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    sandp_df['Dividend Yield'] = sandp_df['Dividend Yield'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    sandp_df['T.Bond rate'] = sandp_df['T.Bond rate'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    sandp_df['Return on bond'] = sandp_df['Return on bond'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    sandp_df['Aaa Bond Rate'] = sandp_df['Aaa Bond Rate'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    sandp_df['Return on Aaa'] = sandp_df['Return on Aaa'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    sandp_df['Baa Bond Rate'] = sandp_df['Baa Bond Rate'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    sandp_df['Return on Baa'] = sandp_df['Return on Baa'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    sandp_df['Returns on Real Estate'] = sandp_df['Returns on Real Estate'].astype(str).str.replace(r'[%]', '', regex=True).str.replace(',', '.').astype(float)
    sandp_df['Year'] = pd.to_numeric(sandp_df['Year'], errors='coerce').astype('Int64')
    sandp_df = sandp_df.dropna(subset=['Year'])
    sandp_df['Year'] = pd.to_datetime(sandp_df['Year'].astype(str) + '-01-01', errors='coerce')
    if sandp_df['Year'].isna().any():
        print("\nWarning: Invalid dates in S&P 500 & Raw Data. Problematic rows:")
        print(sandp_df[sandp_df['Year'].isna()][['Year', 'Return']])
    sandp_df = sandp_df.dropna(subset=['Year'])
    sandp_df['Year'] = sandp_df['Year'].dt.strftime('%Y-%m-%d')
    print("\n S&P 500 & Raw Data DataFrame (cleaned):")
    print(sandp_df.head(10))
    print("S&P 500 & Raw Data:", sandp_df['Year'].str[:4].astype(int).min(), "to", sandp_df['Year'].str[:4].astype(int).max())
    sandp_df.to_csv(os.path.join(target_dir, "S&P 500 & Raw Data.csv"), index=False)



    # Print cleaned data
    print("\nMoody\'s Seasoned Corporate Bond Yield DataFrame (cleaned):")
    print(moody_df.head())
    print("\nCombined Gold and Home Prices DataFrame (cleaned):")
    print(combined_df.head())
    print("\nShiller Home Prices DataFrame (cleaned):")
    print(shiller_df.head())
    print("\nCase-Shiller DataFrame (cleaned):")
    print(case_shiller_df.head())
    print("\nInflation Rate DataFrame (cleaned):")
    print(inflation_df.head())
    print("\nT. Bill Rates DataFrame (cleaned):")
    print(t_bill_df.head())
    print("\nT. Bond yield & return DataFrame (cleaned):")
    print(bond_yield_df.head())
    print("\nSmall Cap DataFrame (cleaned):")
    print(small_cap_df.head())
    print("\nS&P 500 & Raw Data DataFrame (cleaned):")
    print(sandp_df.head())

except Exception as e:
    print(f"Error: {e}")