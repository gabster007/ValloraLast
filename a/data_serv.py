import json
from typing import List, Dict, Optional
from pydantic import BaseModel
from pathlib import Path
import yfinance as yf
import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from datetime import datetime, timedelta
import logging

# Configurar logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class FinancialData(BaseModel):
    CD_CONTA: str
    DS_CONTA: str
    VL_CONTA: float

class IndicatorData(BaseModel):
    indicator_name: str
    value: str

class BetaMetrics(BaseModel):
    Beta: float
    Correlation: float
    Vol_Daily: float
    Vol_Annual: float
    Last_Update: str

class CompanyInfo(BaseModel):
    CD_CVM: str
    CNPJ_CIA: str
    DENOM_COMERC: str
    DT_REG: str
    DT_CONST: str
    DT_CANCEL: str
    MOTIVO_CANCEL: str
    SIT: str
    DT_INI_SIT: str
    SETOR_ATIV: str
    TP_MERC: str
    CATEG_REG: str
    DT_INI_CATEG: str
    SIT_EMISSOR: str
    DT_INI_SIT_EMISSOR: str
    CONTROLE_ACIONARIO: str
    LOGRADOURO: str
    MUN: str
    UF: str
    PAIS: str
    CEP: str
    DDD_TEL: str
    TEL: str
    EMAIL: str
    TP_RESP: str
    RESP: str
    DDD_TEL_RESP: str
    TEL_RESP: str
    EMAIL_RESP: str
    AUDITOR: str

class DataService:
    BASE_DATA_PATH = Path(r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\backend\data\Clean_Data_Json")
    TICKER_FILE = BASE_DATA_PATH / "dados_empresa" / "ticker_b3.json"
    COMPANY_INFO_FILE = BASE_DATA_PATH / "dados_empresa" / "cad_cia_aberta.json"

    @staticmethod
    def load_ticker_map() -> Dict[str, List[str]]:
        """Load mapping from companyName to list of Yahoo Finance tickers from ticker_b3.json."""
        try:
            with open(DataService.TICKER_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            ticker_map = {}
            for item in data:
                company_name = item.get("companyName", "").upper()
                issuing_company = item.get("issuingCompany", "")
                suffixes = ["3.SA", "4.SA", "11.SA"]
                tickers = [f"{issuing_company}{suffix}" for suffix in suffixes]
                if company_name:
                    ticker_map[company_name] = tickers
            logging.info(f"Loaded {len(ticker_map)} company ticker mappings from ticker_b3.json")
            return ticker_map
        except Exception as e:
            logging.error(f"Failed to load ticker_b3.json: {str(e)}")
            return {}

    @staticmethod
    async def get_financial_data(statement_type: str, company_name: str, year: int) -> List[FinancialData]:
        print(f"Starting get_financial_data: statement_type={statement_type}, company_name={company_name}, year={year}")

        statement_folder = {
            "BPA": "BPA",
            "BPP": "BPP",
            "DRE": "DRE"
        }.get(statement_type.upper())
        if not statement_folder:
            raise ValueError("Invalid statement type. Use BPA, BPP, or DRE")

        file_name = f"dfp_cia_aberta_{statement_type.upper()}_con_{year}.json"
        file_path = DataService.BASE_DATA_PATH / statement_folder / file_name

        print(f"Attempting to access file: {file_path}")

        if not file_path.exists():
            print(f"File does not exist: {file_path}")
            raise FileNotFoundError(f"File {file_path} does not exist")

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            print(f"JSON decode error: {e}")
            raise

        print(f"Total records in file: {len(data)}")
        print(f"Input company name: {company_name}")

        company_records = [
            item for item in data
            if item["DENOM_CIA"].upper() == company_name.upper()
            and item["DT_REFER"].startswith(str(year))
        ]
        print(f"Records for {company_name} in {year}: {len(company_records)}")
        if company_records:
            print(f"Sample record: {company_records[0]}")

        filtered_data = [
            {
                "CD_CONTA": item["CD_CONTA"],
                "DS_CONTA": item["DS_CONTA"].encode("utf-8").decode("utf-8"),
                "VL_CONTA": item["VL_CONTA"] * 1000  # Escala MIL
            }
            for item in data
            if item["DENOM_CIA"].upper() == company_name.upper()
            and item["DT_REFER"].startswith(str(year))
            and item["ORDEM_EXERC"] == "ÚLTIMO"
        ]

        print(f"Records after filtering: {len(filtered_data)}")
        if not filtered_data:
            unique_companies = sorted(set(item["DENOM_CIA"] for item in data))
            unique_dates = sorted(set(item["DT_REFER"][:4] for item in data))
            sample_records = [
                {
                    "DENOM_CIA": item["DENOM_CIA"],
                    "DT_REFER": item["DT_REFER"],
                    "ORDEM_EXERC": item.get("ORDEM_EXERC", "N/A")
                }
                for item in data[:5]
            ]
            print(f"Sample records: {sample_records}")
            print(f"Available companies: {unique_companies[:10]} (total: {len(unique_companies)})")
            print(f"Available years: {unique_dates}")
            raise ValueError(f"No data found for {company_name} in {year} for {statement_type}")

        return [FinancialData(**item) for item in filtered_data]

    @staticmethod
    async def get_indicator_values(company_name: str, year: int, codes: Dict[str, List[str]]) -> Dict[str, Dict[str, float]]:
        result = {"BPA": {}, "BPP": {}, "DRE": {}}

        for statement_type in ["BPA", "BPP", "DRE"]:
            statement_folder = {
                "BPA": "BPA",
                "BPP": "BPP",
                "DRE": "DRE"
            }.get(statement_type)
            file_name = f"dfp_cia_aberta_{statement_type}_con_{year}.json"
            file_path = DataService.BASE_DATA_PATH / statement_folder / file_name

            if not file_path.exists():
                print(f"File does not exist: {file_path}")
                continue

            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except json.JSONDecodeError as e:
                print(f"JSON decode error for {statement_type}: {e}")
                continue

            filtered_data = [
                item for item in data
                if item["DENOM_CIA"].upper() == company_name.upper()
                and item["DT_REFER"].startswith(str(year))
                and item["ORDEM_EXERC"] == "ÚLTIMO"
            ]

            requested_codes = codes.get(statement_type, [])
            for code in requested_codes:
                exact_match = next((item["VL_CONTA"] * 1000 for item in filtered_data if item["CD_CONTA"] == code), None)
                if exact_match is not None:
                    result[statement_type][code] = exact_match
                    continue

                partial_match = next((item["VL_CONTA"] * 1000 for item in filtered_data if item["CD_CONTA"].startswith(code)), None)
                if partial_match is not None:
                    result[statement_type][code] = partial_match
                else:
                    result[statement_type][code] = 0.0

        return result

    @staticmethod
    async def calculate_beta(company_name: str, period: str) -> Optional[BetaMetrics]:
        """Calculate Beta and related metrics for a company using daily returns."""
        ticker_map = DataService.load_ticker_map()
        tickers = ticker_map.get(company_name.upper())
        if not tickers:
            logging.error(f"No tickers found for company: {company_name}")
            raise ValueError(f"No tickers found for company: {company_name}")

        # Determine date range
        end_date = datetime.now().date()
        period_map = {
            "1y": timedelta(days=365),
            "3y": timedelta(days=3*365),
            "5y": timedelta(days=5*365),
            "10y": timedelta(days=10*365)
        }
        start_date = end_date - period_map.get(period, timedelta(days=365))

        valid_ticker = None
        asset_data = None
        for ticker in tickers:
            try:
                logging.info(f"Attempting to fetch data for ticker: {ticker}")
                asset_data = yf.Ticker(ticker).history(start=start_date, end=end_date, interval="1d")['Close']
                if len(asset_data) >= 30:  # Require at least 30 days
                    valid_ticker = ticker
                    break
            except Exception as e:
                logging.warning(f"Failed to fetch data for {ticker}: {str(e)}")
                continue

        if valid_ticker is None or asset_data is None:
            logging.error(f"No valid data for any tickers of {company_name}: {tickers}")
            raise ValueError(f"No valid data for company: {company_name}")

        try:
            # Fetch benchmark data (^BVSP)
            bench_data = yf.Ticker('^BVSP').history(start=start_date, end=end_date, interval="1d")['Close']
            
            # Align data
            df = pd.DataFrame({'Asset': asset_data, 'Benchmark': bench_data}).dropna()
            logging.info(f"Aligned data for {valid_ticker}: {len(df)} days")
            if len(df) < 30:
                logging.error(f"Insufficient daily data for {valid_ticker}: {len(df)} days")
                raise ValueError(f"Insufficient data for {valid_ticker}: {len(df)} days")
            
            # Calculate daily returns
            df["% Asset"] = df["Asset"].pct_change()
            df["% Benchmark"] = df["Benchmark"].pct_change()
            df = df[1:]  # Drop first row (NaN)
            
            # Beta (linear regression)
            X = df["% Benchmark"].values.reshape(-1, 1)
            Y = df["% Asset"].values.reshape(-1, 1)
            reg = LinearRegression().fit(X, Y)
            beta = round(reg.coef_[0][0], 2)
            
            # Correlation
            corr = round(df["% Asset"].corr(df["% Benchmark"]), 2)
            
            # Volatility
            vol_daily = round(df["% Asset"].std() * 100, 2)  # %
            vol_annual = round(vol_daily * np.sqrt(252), 2)  # Annualized
            
            logging.info(f"Calculated metrics for {valid_ticker}: Beta={beta}, Corr={corr}, Vol_Daily={vol_daily}%, Vol_Annual={vol_annual}%")
            
            return BetaMetrics(
                Beta=beta,
                Correlation=corr,
                Vol_Daily=vol_daily,
                Vol_Annual=vol_annual,
                Last_Update=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            )
        except Exception as e:
            logging.error(f"Error calculating beta for {company_name} ({valid_ticker}): {str(e)}")
            raise ValueError(f"Error calculating beta for {company_name}: {str(e)}")

    @staticmethod
    async def get_company_info(company_name: str) -> Optional[CompanyInfo]:
        """Fetch company information from cad_cia_aberta.json by DENOM_COMERC."""
        print(f"Starting get_company_info: company_name={company_name}")

        file_path = DataService.COMPANY_INFO_FILE
        print(f"Attempting to access file: {file_path}")

        if not file_path.exists():
            print(f"File does not exist: {file_path}")
            raise FileNotFoundError(f"File {file_path} does not exist")

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            print(f"JSON decode error: {e}")
            raise ValueError(f"Error reading company info file: {str(e)}")

        print(f"Total records in file: {len(data)}")
        print(f"Input company name: {company_name}")

        # Find company by DENOM_COMERC (case-insensitive)
        company_record = next(
            (item for item in data if item.get("DENOM_COMERC", "").upper() == company_name.upper()),
            None
        )

        if not company_record:
            unique_companies = sorted(set(item.get("DENOM_COMERC", "") for item in data))
            print(f"Available companies: {unique_companies[:10]} (total: {len(unique_companies)})")
            raise ValueError(f"No company found with name: {company_name}")

        print(f"Found company: {company_record['DENOM_COMERC']}")
        return CompanyInfo(**company_record)