import yfinance as yf
import pandas as pd
import numpy as np
import json
import requests
from sklearn.linear_model import LinearRegression
from datetime import datetime, timedelta
from typing import Optional, Dict, List
from pydantic import BaseModel
import logging
import traceback
from fastapi import HTTPException
from .data_service import DataService, FinancialData
from .wallet_service import Wallet, Stock, WalletService
import math
import time
import backoff

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('backend.log')
    ]
)

class BetaMetrics(BaseModel):
    Beta: float
    Correlation: float
    Vol_Daily: float
    Vol_Annual: float
    Last_Update: str

class FinancialIndicator(BaseModel):
    name: str
    value: Optional[float]
    unit: str

class ValuationResult(BaseModel):
    method: str
    value: Optional[float]
    unit: str

class StockPrice(BaseModel):
    ticker: str
    current_price: float
    currency: str
    last_update: str

class HistoricalPrice(BaseModel):
    date: str
    close: float

class TimeSeriesPoint(BaseModel):
    date: str
    value: float

class StockMetrics(BaseModel):
    ticker: str
    total_return: float
    annualized_return: float
    volatility: float
    current_value: float
    series: List[TimeSeriesPoint]
    beta: Optional[float] = None

class WalletMetrics(BaseModel):
    total_value: float
    total_return: float
    annualized_return: float
    volatility: float
    sharpe_ratio: float
    treynor_ratio: float
    sortino_ratio: float
    jensen_alpha: float
    tracking_error: float
    wallet_series: List[TimeSeriesPoint]
    stock_metrics: List[StockMetrics]
    cdi_series: List[TimeSeriesPoint]
    ibovespa_series: List[TimeSeriesPoint]
    correlation_matrix: Dict[str, Dict[str, float]]
    last_update: str
    annualized_risk_return: Optional[Dict[str, Dict[str, float]]] = None
    cdi_performance_percentage: Optional[float] = None
    portfolio_beta: Optional[float] = None

class AnalysisService:
    @staticmethod
    async def resolve_ticker(company_name: str, preferred_ticker: Optional[str] = None) -> tuple[Optional[str], List[str], str]:
        """Resolve company_name to codeCVM, list of yfinance tickers, and companyName."""
        logging.info(f"Resolving company_name: {company_name}, preferred_ticker: {preferred_ticker}")
        code_cvm = await DataService.get_code_cvm(company_name)
        if not code_cvm:
            logging.warning(f"No codeCVM found for search term: {company_name}, using ticker as fallback")
            return None, [company_name], company_name

        ticker_map = DataService.load_ticker_map()
        tickers = ticker_map.get(code_cvm)
        if not tickers or not isinstance(tickers, list):
            logging.error(f"No valid tickers found for codeCVM: {code_cvm}, company: {company_name}")
            raise ValueError(f"No tickers found for company: {company_name}")

        try:
            with open(DataService.TICKER_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            company_name_db = ""
            for item in data:
                if str(item.get("codeCVM", "")) == code_cvm:
                    company_name_db = str(item.get("companyName", ""))
                    break
            if not company_name_db:
                logging.error(f"No companyName found for codeCVM: {code_cvm}")
                raise ValueError(f"No companyName found for company: {company_name}")
        except Exception as e:
            logging.error(f"Error resolving companyName for codeCVM {code_cvm}: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Error resolving ticker: {str(e)}")

        if preferred_ticker and preferred_ticker.upper() in [t.upper() for t in tickers]:
            tickers = [preferred_ticker] + [t for t in tickers if t.upper() != preferred_ticker.upper()]
        elif preferred_ticker:
            logging.warning(f"Preferred ticker {preferred_ticker} not found in tickers: {tickers}")

        logging.info(f"Resolved codeCVM {code_cvm} to tickers: {tickers}, companyName: {company_name_db}")
        return code_cvm, tickers, company_name_db

    @staticmethod
    async def calculate_beta(company_name: str, period: str, preferred_ticker: Optional[str] = None) -> Optional[BetaMetrics]:
        """Calculate Beta and related metrics for a company using daily returns."""
        try:
            logging.info(f"Calculating beta for company: {company_name}, period: {period}, preferred_ticker: {preferred_ticker}")
            code_cvm, tickers, resolved_company_name = await AnalysisService.resolve_ticker(company_name, preferred_ticker)

            end_date = datetime.now().date() + timedelta(days=1)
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
                    @backoff.on_exception(backoff.expo, Exception, max_tries=5, max_time=60)
                    def fetch_history():
                        data = yf.Ticker(ticker).history(start=start_date, end=end_date, interval="1d")['Close']
                        if data.empty:
                            raise ValueError(f"Empty data returned for {ticker}")
                        return data
                    asset_data = fetch_history()
                    valid_ticker = ticker
                    break
                except Exception as e:
                    logging.warning(f"Failed to fetch data for {ticker}: {str(e)}")
                    if ticker == preferred_ticker:
                        logging.error(f"Preferred ticker {preferred_ticker} failed, stopping attempts")
                        return None
                    continue

            if valid_ticker is None or asset_data is None or asset_data.empty:
                logging.error(f"No valid data for any tickers of {company_name}: {tickers}")
                return None

            @backoff.on_exception(backoff.expo, Exception, max_tries=5, max_time=60)
            def fetch_bench():
                data = yf.Ticker('^BVSP').history(start=start_date, end=end_date, interval="1d")['Close']
                if data.empty:
                    raise ValueError("Empty IBOVESPA data")
                return data
            bench_data = fetch_bench()
            
            df = pd.DataFrame({'Asset': asset_data, 'Benchmark': bench_data}).dropna()
            logging.info(f"Aligned data for {valid_ticker}: {len(df)} days")
            if len(df) < 30:
                logging.error(f"Insufficient daily data for {valid_ticker}: {len(df)} days")
                return None
            
            df["% Asset"] = df["Asset"].pct_change()
            df["% Benchmark"] = df["Benchmark"].pct_change()
            df = df[1:]
            
            X = df["% Benchmark"].values.reshape(-1, 1)
            Y = df["% Asset"].values.reshape(-1, 1)
            reg = LinearRegression().fit(X, Y)
            beta = round(float(reg.coef_[0][0]), 2)
            
            corr = round(float(df["% Asset"].corr(df["% Benchmark"])), 2)
            
            vol_daily = round(float(df["% Asset"].std() * 100), 2)
            vol_annual = round(float(vol_daily * np.sqrt(252)), 2)
            
            logging.info(f"Calculated metrics for {valid_ticker}: Beta={beta}, Corr={corr}, Vol_Daily={vol_daily}%, Vol_Annual={vol_annual}%")
            
            return BetaMetrics(
                Beta=beta,
                Correlation=corr,
                Vol_Daily=vol_daily,
                Vol_Annual=vol_annual,
                Last_Update=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            )
        except Exception as e:
            logging.error(f"Error calculating beta for {company_name}: {str(e)}\n{traceback.format_exc()}")
            return None

    @staticmethod
    async def calculate_indicators(company_name: str, year: int) -> Dict[str, List[FinancialIndicator]]:
        """Calculate financial indicators for Endividamento, Rentabilidade, Eficiência, and Valuation."""
        result = {
            "Endividamento": [],
            "Rentabilidade": [],
            "Eficiência": [],
            "Valuation": []
        }
        try:
            code_cvm, _, resolved_company_name = await AnalysisService.resolve_ticker(company_name)
        except ValueError:
            resolved_company_name = company_name

        try:
            bpa_data = await DataService.get_financial_data("BPA", resolved_company_name, year) or []
            bpp_data = await DataService.get_financial_data("BPP", resolved_company_name, year) or []
            dre_data = await DataService.get_financial_data("DRE", resolved_company_name, year) or []

            def get_value(data: List[FinancialData], cd_conta: str, allow_partial: bool = False) -> float:
                for item in data:
                    if allow_partial and item.CD_CONTA.startswith(cd_conta) or item.CD_CONTA == cd_conta:
                        return item.VL_CONTA
                return 0.0

            codes = {
                "BPA": {
                    "total_assets": "1",
                    "current_assets": "1.01",
                    "non_current_assets": "1.02",
                    "cash": "1.01.01"
                },
                "BPP": {
                    "total_liabilities": "2",
                    "current_liabilities": "2.01",
                    "non_current_liabilities": "2.02",
                    "ST Loans and Financing": "2.01.04.01",
                    "ST Debentures": "2.01.04.02",
                    "ST Lease Financing": "2.02.04.03",
                    "LT Loans and Financing": "2.02.04.01",
                    "LT Debentures": "2.02.04.02",
                    "LT Lease Financing": "2.02.04.03",
                    "equity": "2.03",
                },
                "DRE": {
                    "revenue": "3.01",
                    "gross_profit": "3.03",
                    "ebit": "3.05",
                    "financial_debt": "3.06.02",
                    "net_income": "3.11",
                    "minority_interest": "3.11.02",
                    "depreciation": "7.04.01"
                }
            }

            # Extract financial data using the codes BPA:
            total_assets = get_value(bpa_data, codes["BPA"]["total_assets"])
            current_assets = get_value(bpa_data, codes["BPA"]["current_assets"])
            non_current_assets = get_value(bpa_data, codes["BPA"]["non_current_assets"])
            cash = get_value(bpa_data, codes["BPA"]["cash"])

            # Extract financial data using the codes BPP
            total_liabilities = get_value(bpp_data, codes["BPP"]["total_liabilities"])
            current_liabilities = get_value(bpp_data, codes["BPP"]["current_liabilities"])
            non_current_liabilities = get_value(bpp_data, codes["BPP"]["non_current_liabilities"])
            short_term_loans_financing = get_value(bpp_data, codes["BPP"]["ST Loans and Financing"])
            short_term_debentures = get_value(bpp_data, codes["BPP"]["ST Debentures"])
            short_term_lease_financing = get_value(bpp_data, codes["BPP"]["ST Lease Financing"])
            long_term_loans_financing = get_value(bpp_data, codes["BPP"]["LT Loans and Financing"])
            long_term_debentures = get_value(bpp_data, codes["BPP"]["LT Debentures"])
            long_term_lease_financing = get_value(bpp_data, codes["BPP"]["LT Lease Financing"])          
            equity = get_value(bpp_data, codes["BPP"]["equity"])
            total_liabilities = get_value(bpp_data, codes["BPP"]["total_liabilities"])

            # Extract financial data using the codes DRE
            revenue = get_value(dre_data, codes["DRE"]["revenue"])
            gross_profit = get_value(dre_data, codes["DRE"]["gross_profit"])
            ebit = get_value(dre_data, codes["DRE"]["ebit"])
            net_income = get_value(dre_data, codes["DRE"]["net_income"])
            minority_interest = get_value(dre_data, codes["DRE"]["minority_interest"])
            depreciation = get_value(dre_data, codes["DRE"]["depreciation"], allow_partial=True)
            financial_debt = get_value(dre_data, codes["DRE"]["financial_debt"], allow_partial=True)

            # Calculate financial 
            short_term_debt = short_term_loans_financing + short_term_debentures + short_term_lease_financing
            long_term_debt = long_term_loans_financing + long_term_debentures + long_term_lease_financing
            total_debt = short_term_debt + long_term_debt
            net_debt = total_debt - cash
            ebitda = ebit - depreciation
            debt_to_ebitda = net_debt / ebitda if ebitda != 0 else None
            net_debt_to_equity = net_debt / equity if equity != 0 else None
            equity_to_assets = equity / total_assets if total_assets != 0 else None
            general_debt = (total_liabilities - equity) / total_assets if total_assets != 0 else None
            current_liquidity = current_assets / current_liabilities if current_liabilities != 0 else None
            k_debt = ((total_debt / financial_debt)*-1) if financial_debt != 0 else None
            short_long_loans_financing = (short_term_loans_financing + short_term_debentures) + long_term_loans_financing + long_term_debentures
            equity_plus_thirdPartyequity = short_long_loans_financing + equity

            result["Endividamento"].extend([
                FinancialIndicator(name="Dívida Líquida/EBITDA", value=round(debt_to_ebitda, 2) if debt_to_ebitda is not None else None, unit="x"),
                FinancialIndicator(name="Dívida Líquida/Patrimônio Líquido", value=round(net_debt_to_equity, 2) if net_debt_to_equity is not None else None, unit="x"),
                FinancialIndicator(name="Patrimônio Líquido/Ativos", value=round(equity_to_assets, 2) if equity_to_assets is not None else None, unit="x"),
                FinancialIndicator(name="Endividamento Geral", value=round(general_debt, 2) if general_debt is not None else None, unit="x"),
                FinancialIndicator(name="Liquidez Corrente", value=round(current_liquidity, 2) if current_liquidity is not None else None, unit="x")
            ])

            adjusted_net_income = net_income - minority_interest
            roe = (adjusted_net_income / equity * 100) if equity != 0 else None
            roa = (adjusted_net_income / total_assets * 100) if total_assets != 0 else None
            roic = (ebit / total_liabilities * 100) if total_liabilities != 0 else None
            asset_turnover = revenue / total_assets if total_assets != 0 else None

            result["Rentabilidade"].extend([
                FinancialIndicator(name="ROE", value=round(roe, 2) if roe is not None else None, unit="%"),
                FinancialIndicator(name="ROA", value=round(roa, 2) if roa is not None else None, unit="%"),
                FinancialIndicator(name="ROIC", value=round(roic, 2) if roic is not None else None, unit="%"),
                FinancialIndicator(name="Giro do Ativo", value=round(asset_turnover, 2) if asset_turnover is not None else None, unit="x")
            ])

            gross_margin = (gross_profit / revenue * 100) if revenue != 0 else None
            ebit_margin = (ebit / revenue * 100) if revenue != 0 else None
            net_margin = (adjusted_net_income / revenue * 100) if revenue != 0 else None

            result["Eficiência"].extend([
                FinancialIndicator(name="Margem Bruta", value=round(gross_margin, 2) if gross_margin is not None else None, unit="%"),
                FinancialIndicator(name="Margem EBIT", value=round(ebit_margin, 2) if ebit_margin is not None else None, unit="%"),
                FinancialIndicator(name="Margem Líquida", value=round(net_margin, 2) if net_margin is not None else None, unit="%")
            ])

            total_shares = await DataService.get_total_shares(resolved_company_name, year)
            
            vpa = equity / total_shares if total_shares and total_shares > 0 and equity != 0 else None
            result["Valuation"].append(
                FinancialIndicator(name="Valor Patrimonial por Ação", value=round(vpa, 2) if vpa is not None else None, unit="BRL")
            )

            lpa = adjusted_net_income / total_shares if total_shares and total_shares > 0 and adjusted_net_income != 0 else None
            result["Valuation"].append(
                FinancialIndicator(name="Lucro por Ação", value=round(lpa, 2) if lpa is not None else None, unit="BRL")
            )

            logging.info(f"Calculated indicators for {resolved_company_name} in {year}")
            return result

        except Exception as e:
            logging.error(f"Error calculating indicators for {company_name}: {str(e)}\n{traceback.format_exc()}")
            return result

    @staticmethod
    async def calculate_valuation(company_name: str, year: int) -> List[ValuationResult]:
        """Calculate valuation metrics for a company, including Graham Valuation."""
        try:
            logging.info(f"Calculating valuation for company: {company_name}, year: {year}")
            indicators = await AnalysisService.calculate_indicators(company_name, year)
            valuation_indicators = indicators.get("Valuation", [])

            lpa = None
            vpa = None
            for indicator in valuation_indicators:
                if indicator.name == "Lucro por Ação":
                    lpa = indicator.value
                elif indicator.name == "Valor Patrimonial por Ação":
                    vpa = indicator.value

            results = []

            if lpa and vpa and lpa > 0 and vpa > 0:
                graham_value = math.sqrt(22.5 * lpa * vpa)
                results.append(
                    ValuationResult(
                        method="Graham Valuation",
                        value=round(graham_value, 2),
                        unit="BRL"
                    )
                )
            else:
                logging.warning(f"Could not calculate Graham Valuation for {company_name}: LPA={lpa}, VPA={vpa}")
                results.append(
                    ValuationResult(
                        method="Graham Valuation",
                        value=None,
                        unit="BRL"
                    )
                )

            logging.info(f"Calculated valuation for {company_name}: {results}")
            return results

        except Exception as e:
            logging.error(f"Error calculating valuation for {company_name}: {str(e)}\n{traceback.format_exc()}")
            return [ValuationResult(method="Graham Valuation", value=None, unit="BRL")]

    @staticmethod
    async def calculate_wallet_metrics(wallet_id: str, period: str = "1y") -> WalletMetrics:
        """Calculate returns, risk-adjusted metrics, and correlation matrix for a wallet."""
        try:
            logging.info(f"Calculating metrics for wallet: {wallet_id}, period: {period}")
            wallet = WalletService.get_wallet(wallet_id)
            if not wallet or not wallet.stocks:
                logging.error(f"Wallet ID {wallet_id} not found or empty")
                raise HTTPException(status_code=404, detail=f"Wallet ID {wallet_id} not found or empty")

            end_date = datetime.now().date() + timedelta(days=1)  # 2025-07-06
            period_map = {
                "1y": timedelta(days=365),
                "3y": timedelta(days=3*365),
                "5y": timedelta(days=5*365)
            }
            period_start = end_date - period_map.get(period, timedelta(days=365))

            total_value = 0.0
            weights = []
            current_prices = {}
            stock_histories = {}
            stock_metrics = []

            ticker_map = DataService.load_ticker_map()
            valid_tickers = []
            for stock in wallet.stocks:
                ticker = stock.ticker.upper()
                found = False
                for code, tickers in ticker_map.items():
                    if ticker in [t.upper() for t in tickers]:
                        valid_tickers.append(ticker)
                        found = True
                        break
                if not found:
                    logging.warning(f"Invalid ticker in wallet {wallet_id}: {ticker}")

            if not valid_tickers:
                logging.warning(f"No valid tickers for wallet {wallet_id}")
                date_range = pd.date_range(start=period_start, end=end_date, freq='B')
                wallet_series = [TimeSeriesPoint(date=date.strftime('%Y-%m-%d'), value=0.0) for date in date_range]
                return WalletMetrics(
                    total_value=0.0,
                    total_return=0.0,
                    annualized_return=0.0,
                    volatility=0.0,
                    sharpe_ratio=0.0,
                    treynor_ratio=0.0,
                    sortino_ratio=0.0,
                    jensen_alpha=0.0,
                    tracking_error=0.0,
                    wallet_series=wallet_series,
                    stock_metrics=[],
                    cdi_series=[TimeSeriesPoint(date=date.strftime('%Y-%m-%d'), value=0.0) for date in date_range],
                    ibovespa_series=[TimeSeriesPoint(date=date.strftime('%Y-%m-%d'), value=0.0) for date in date_range],
                    correlation_matrix={},
                    last_update=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    cdi_performance_percentage=0.0,
                    portfolio_beta=0.0
                )

            logging.info(f"Valid tickers for wallet {wallet_id}: {valid_tickers}")

            # Determine portfolio start date (earliest purchase date or period_start)
            start_dates = []
            for stock in wallet.stocks:
                try:
                    purchase_date = pd.to_datetime(stock.purchase_date, format='mixed').date()
                    if purchase_date > datetime.now().date():
                        logging.warning(f"Future purchase date detected for {stock.ticker}: {purchase_date}, correcting to today")
                        purchase_date = datetime.now().date()
                    start_dates.append(purchase_date)
                except Exception as e:
                    logging.warning(f"Invalid purchase date for {stock.ticker}: {stock.purchase_date}, using period_start")
                    start_dates.append(period_start)
            
            start_date = min(start_dates) if start_dates else period_start
            start_date = max(start_date, period_start)
            logging.debug(f"Using portfolio start_date: {start_date} for wallet {wallet_id}")

            # Create a consistent business-day date range
            date_range = pd.date_range(start=start_date, end=datetime.now().date(), freq='B')
            trading_days = len(date_range)

            # Fetch IBOVESPA data
            ibov_series = []
            ibov_data = pd.Series()
            try:
                @backoff.on_exception(backoff.expo, Exception, max_tries=5, max_time=60)
                def fetch_ibov():
                    data = yf.Ticker('^BVSP').history(start=start_date, end=end_date, interval="1d")['Close']
                    if data.empty:
                        raise ValueError("Empty IBOVESPA data")
                    return data
                ibov_data = fetch_ibov()
                ibov_data.index = ibov_data.index.tz_localize(None)
                ibov_data = ibov_data[~ibov_data.index.duplicated(keep='last')]
                ibov_data = ibov_data.reindex(date_range, method='ffill')
                ibov_returns = ibov_data.pct_change().dropna()
                ibov_base = ibov_data.iloc[0] if not ibov_data.empty else 1.0
                ibov_relative = ((ibov_data / ibov_base - 1) * 100)
                ibov_series = [
                    TimeSeriesPoint(date=str(date.date()), value=np.nan_to_num(round(value, 2), nan=0.0))
                    for date, value in ibov_relative.items()
                ]
            except Exception as e:
                logging.error(f"Failed to fetch IBOVESPA data: {str(e)}\n{traceback.format_exc()}")
                ibov_series = [TimeSeriesPoint(date=date.strftime('%Y-%m-%d'), value=0.0) for date in date_range]

            # Fetch CDI data
            cdi_data = []
            start_date_str = start_date.strftime('%d/%m/%Y')
            end_date_str = datetime.now().date().strftime('%d/%m/%Y')
            bc_url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados?formato=json&dataInicial={start_date_str}&dataFinal={end_date_str}"
            try:
                @backoff.on_exception(backoff.expo, requests.RequestException, max_tries=5, max_time=60)
                def fetch_cdi():
                    response = requests.get(bc_url)
                    response.raise_for_status()
                    return response.json()
                bc_json = fetch_cdi()
                cdi_data.extend([
                    {'date': item['data'], 'value': float(item['valor'])}
                    for item in bc_json
                    if item['data'] >= start_date_str
                ])
            except Exception as e:
                logging.error(f"Failed to fetch CDI data: {str(e)}\n{traceback.format_exc()}")

            if not cdi_data:
                logging.warning(f"No CDI data; using fallback")
                cdi_data = [{'date': date.strftime('%d/%m/%Y'), 'value': 0.039270} for date in pd.date_range(start=start_date, end=datetime.now().date(), freq='D')]

            cdi_df = pd.DataFrame(cdi_data, columns=['date', 'value']).drop_duplicates(subset='date')
            try:
                cdi_df['date'] = pd.to_datetime(cdi_df['date'], format='%d/%m/%Y', dayfirst=True)
            except Exception as e:
                logging.error(f"Failed to parse CDI dates: {str(e)}\n{traceback.format_exc()}")
                cdi_df['date'] = pd.to_datetime(cdi_df['date'], errors='coerce')
                cdi_df = cdi_df.dropna(subset=['date'])

            cdi_df = cdi_df.sort_values('date').set_index('date')
            cdi_df = cdi_df.reindex(pd.date_range(start=start_date, end=datetime.now().date(), freq='D')).ffill()
            cdi_df['daily_rate'] = cdi_df['value'] / 100
            acum_cdi = (1 + cdi_df['daily_rate']).cumprod() - 1
            cdi_relative = acum_cdi * 100
            cdi_series = [
                TimeSeriesPoint(date=str(date.date()), value=np.nan_to_num(round(value, 2), nan=0.0))
                for date, value in cdi_relative.items()
            ]
            risk_free_rate = cdi_df['daily_rate'].mean() * 252 if not cdi_df.empty else 0.039270 / 100

            # Process each stock
            initial_portfolio_value = sum(stock.quantity * stock.purchase_price for stock in wallet.stocks)  # R$ 182.28
            portfolio_values = []
            today = datetime.now().date()  # 2025-07-05
            for stock in wallet.stocks:
                ticker = stock.ticker.upper()
                if ticker not in valid_tickers:
                    continue
                try:
                    asset = yf.Ticker(ticker)
                    current_price = None
                    @backoff.on_exception(backoff.expo, Exception, max_tries=5, max_time=60)
                    def fetch_price():
                        if hasattr(asset, 'fast_info') and 'lastPrice' in asset.fast_info:
                            return float(asset.fast_info['lastPrice'])
                        price_data = asset.info.get('regularMarketPrice')
                        if price_data is not None:
                            return float(price_data)
                        raise ValueError("No price data available")
                    try:
                        current_price = fetch_price()
                    except Exception as e:
                        logging.warning(f"Failed to fetch real-time price for {ticker}: {str(e)}")
                        current_price = stock.purchase_price
                    current_prices[ticker] = current_price
                    stock_value = stock.quantity * current_price
                    total_value += stock_value
                    weights.append(stock_value)

                    # Validate and correct purchase date
                    try:
                        stock_start_date = pd.to_datetime(stock.purchase_date, format='mixed').date()
                        if stock_start_date > today:
                            logging.warning(f"Future purchase date for {ticker}: {stock_start_date}, correcting to today")
                            stock_start_date = today
                    except Exception as e:
                        logging.warning(f"Invalid purchase date for {ticker}: {stock.purchase_date}, using period_start")
                        stock_start_date = period_start
                    stock_start_date = max(stock_start_date, period_start)
                    logging.debug(f"Stock {ticker} start_date: {stock_start_date}")

                    # Fetch historical data from stock_start_date
                    hist_data = None
                    try:
                        @backoff.on_exception(backoff.expo, Exception, max_tries=5, max_time=60)
                        def fetch_stock_history():
                            data = yf.Ticker(ticker).history(start=stock_start_date, end=end_date, interval="1d")['Close']
                            if data.empty:
                                raise ValueError("Empty historical data")
                            return data
                        hist_data = fetch_stock_history()
                        hist_data.index = hist_data.index.tz_localize(None)
                        hist_data = hist_data[~hist_data.index.duplicated(keep='last')]
                    except Exception as e:
                        logging.warning(f"No historical data for {ticker}: {str(e)}")
                        hist_data = pd.Series(index=date_range, data=stock.purchase_price)

                    # Align historical data to portfolio's date range
                    hist_data = hist_data.reindex(date_range, method='ffill')
                    # Set prices before purchase date to the purchase price (zero growth pre-purchase)
                    hist_data.loc[hist_data.index < pd.Timestamp(stock_start_date)] = stock.purchase_price

                    # Update with current price if necessary
                    if pd.Timestamp(today) not in hist_data.index:
                        hist_data = pd.concat([
                            hist_data,
                            pd.Series([current_price], index=[pd.Timestamp(today)])
                        ]).sort_index()
                        hist_data = hist_data[~hist_data.index.duplicated(keep='last')]

                    stock_histories[ticker] = hist_data
                    stock_returns = hist_data.pct_change().dropna()
                    purchase_price = stock.purchase_price

                    # Calculate stock metrics
                    total_return = ((current_price / purchase_price - 1) * 100) if purchase_price > 0 else 0.0
                    days = (today - stock_start_date).days
                    trading_days_period = max(1, len(hist_data.dropna()))  # Ensure at least 1 day
                    annualized_return = total_return  # Default to total return for short periods
                    if trading_days_period >= 30:
                        annualized_return = (((1 + total_return / 100) ** (252 / trading_days_period)) - 1) * 100
                    volatility = 0.0
                    if not stock_returns.empty and len(stock_returns) >= 2:
                        volatility = stock_returns.std(ddof=0) * np.sqrt(252) * 100

                    # Calculate relative return series
                    hist_data_relative = ((hist_data / purchase_price - 1) * 100).fillna(0.0)
                    stock_series = [
                        TimeSeriesPoint(date=str(date.date()), value=np.nan_to_num(round(value, 2), nan=0.0))
                        for date, value in hist_data_relative.items()
                    ]

                    beta_metrics = await AnalysisService.calculate_beta(ticker, period)
                    stock_beta = beta_metrics.Beta if beta_metrics and beta_metrics.Beta is not None else None

                    profit_loss = stock.quantity * (current_price - purchase_price)
                    stock_metrics.append(StockMetrics(
                        ticker=ticker,
                        total_return=np.nan_to_num(total_return, nan=0.0),
                        annualized_return=np.nan_to_num(annualized_return, nan=0.0),
                        volatility=np.nan_to_num(volatility, nan=0.0),
                        current_value=np.nan_to_num(stock_value, nan=0.0),
                        series=stock_series,
                        beta=stock_beta
                    ))
                    portfolio_values.append(hist_data * stock.quantity)
                except Exception as e:
                    logging.error(f"Failed to process {ticker}: {str(e)}\n{traceback.format_exc()}")
                    hist_data = pd.Series(index=date_range, data=stock.purchase_price)
                    hist_data.loc[hist_data.index < pd.Timestamp(stock_start_date)] = stock.purchase_price
                    stock_histories[ticker] = hist_data
                    stock_metrics.append(StockMetrics(
                        ticker=ticker,
                        total_return=0.0,
                        annualized_return=0.0,
                        volatility=0.0,
                        current_value=stock.quantity * stock.purchase_price,
                        series=[TimeSeriesPoint(date=date.strftime('%Y-%m-%d'), value=0.0) for date in date_range],
                        beta=None
                    ))
                    portfolio_values.append(hist_data * stock.quantity)

            if not stock_histories:
                logging.warning(f"No valid stock data for wallet {wallet_id}")
                wallet_series = [TimeSeriesPoint(date=date.strftime('%Y-%m-%d'), value=0.0) for date in date_range]
                return WalletMetrics(
                    total_value=0.0,
                    total_return=0.0,
                    annualized_return=0.0,
                    volatility=0.0,
                    sharpe_ratio=0.0,
                    treynor_ratio=0.0,
                    sortino_ratio=0.0,
                    jensen_alpha=0.0,
                    tracking_error=0.0,
                    wallet_series=wallet_series,
                    stock_metrics=stock_metrics,
                    cdi_series=cdi_series,
                    ibovespa_series=ibov_series,
                    correlation_matrix={},
                    last_update=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    cdi_performance_percentage=0.0,
                    portfolio_beta=0.0
                )

            # Calculate portfolio metrics
            prices_df = pd.DataFrame(stock_histories)
            prices_df = prices_df.ffill()
            portfolio_value_df = pd.DataFrame()
            for stock in wallet.stocks:
                if stock.ticker.upper() in prices_df.columns:
                    # Set pre-purchase values to initial investment value (zero growth)
                    temp_series = prices_df[stock.ticker.upper()] * stock.quantity
                    temp_series.loc[temp_series.index < pd.Timestamp(stock.purchase_date)] = stock.quantity * stock.purchase_price
                    portfolio_value_df[stock.ticker.upper()] = temp_series
            portfolio_value_df = portfolio_value_df.sum(axis=1).fillna(0.0)

            if portfolio_value_df.empty or portfolio_value_df.sum() == 0:
                logging.warning(f"Empty portfolio value dataframe for wallet {wallet_id}")
                wallet_series = [TimeSeriesPoint(date=date.strftime('%Y-%m-%d'), value=0.0) for date in date_range]
                return WalletMetrics(
                    total_value=total_value,
                    total_return=0.0,
                    annualized_return=0.0,
                    volatility=0.0,
                    sharpe_ratio=0.0,
                    treynor_ratio=0.0,
                    sortino_ratio=0.0,
                    jensen_alpha=0.0,
                    tracking_error=0.0,
                    wallet_series=wallet_series,
                    stock_metrics=stock_metrics,
                    cdi_series=cdi_series,
                    ibovespa_series=ibov_series,
                    correlation_matrix={},
                    last_update=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    cdi_performance_percentage=0.0,
                    portfolio_beta=0.0
                )

            # Calculate portfolio returns
            portfolio_returns = portfolio_value_df.pct_change().dropna()
            initial_value = initial_portfolio_value  # Use the total initial investment (R$ 182.28)
            portfolio_relative = ((portfolio_value_df / initial_value - 1) * 100).fillna(0.0)
            wallet_series = [
                TimeSeriesPoint(date=str(date.date()), value=np.nan_to_num(round(value, 2), nan=0.0))
                for date, value in portfolio_relative.items()
            ]
            total_return = ((total_value / initial_value - 1) * 100) if initial_value > 0 else 0.0
            days = (today - start_date).days
            trading_days_period = max(1, len(portfolio_value_df.dropna()))  # Ensure at least 1 day
            annualized_return = total_return  # Default to total return for short periods
            if trading_days_period >= 30:
                annualized_return = (((1 + total_return / 100) ** (252 / trading_days_period)) - 1) * 100

            # Calculate portfolio volatility
            weights = np.array(weights) / total_value if total_value > 0 else np.array([1/len(weights)] * len(weights))
            returns_df = prices_df.pct_change().dropna()
            cov_matrix = returns_df.cov() * 252
            volatility = 0.0
            if not cov_matrix.empty:
                volatility = np.sqrt(np.dot(weights.T, np.dot(cov_matrix, weights))) * 100

            # Risk-adjusted metrics
            excess_returns = portfolio_returns - cdi_df['daily_rate'].reindex(portfolio_returns.index, method='ffill')
            sharpe_ratio = (excess_returns.mean() * 252) / (portfolio_returns.std() * np.sqrt(252)) if portfolio_returns.std() > 0 else 0.0

            portfolio_beta = 0.0
            if not ibov_data.empty and not portfolio_returns.empty:
                ibov_returns = ibov_data.pct_change().dropna()
                aligned_returns = pd.DataFrame({
                    'portfolio': portfolio_returns,
                    'ibov': ibov_returns.reindex(portfolio_returns.index, method='ffill')
                }).dropna()
                if not aligned_returns.empty and len(aligned_returns) >= 30:
                    X = aligned_returns['ibov'].values.reshape(-1, 1)
                    Y = aligned_returns['portfolio'].values.reshape(-1, 1)
                    reg = LinearRegression().fit(X, Y)
                    portfolio_beta = float(reg.coef_[0][0])
                else:
                    valid_betas = [sm.beta for sm in stock_metrics if sm.beta is not None]
                    if valid_betas and len(valid_betas) == len(weights):
                        portfolio_beta = np.average(valid_betas, weights=weights[:len(valid_betas)])

            treynor_ratio = ((portfolio_returns.mean() * 252 - risk_free_rate) / portfolio_beta) if portfolio_beta != 0 else 0.0

            downside_returns = portfolio_returns[portfolio_returns < 0]
            downside_deviation = np.sqrt((downside_returns**2).mean()) * np.sqrt(252) if not downside_returns.empty else 0.0
            sortino_ratio = ((portfolio_returns.mean() * 252 - risk_free_rate) / downside_deviation) if downside_deviation != 0 else 0.0

            expected_return = risk_free_rate + portfolio_beta * (ibov_returns.mean() * 252 - risk_free_rate) if not ibov_data.empty else 0.0
            jensen_alpha = (portfolio_returns.mean() * 252 - risk_free_rate) - expected_return if not ibov_data.empty else 0.0

            tracking_error = 0.0
            if not ibov_data.empty:
                tracking_diff = portfolio_returns - ibov_returns.reindex(portfolio_returns.index, method='ffill')
                tracking_error = tracking_diff.std() * np.sqrt(252) * 100 if not tracking_diff.empty else 0.0

            # Correlation matrix
            correlation_matrix = {}
            all_assets = valid_tickers + ['IBOVESPA']
            returns_df['IBOVESPA'] = ibov_returns.reindex(returns_df.index, method='ffill') if not ibov_data.empty else pd.Series(0.0, index=returns_df.index)
            for asset1 in all_assets:
                correlation_matrix[asset1] = {}
                for asset2 in all_assets:
                    if asset1 == asset2:
                        correlation_matrix[asset1][asset2] = 1.0
                    else:
                        corr = returns_df[asset1].corr(returns_df[asset2]) if asset1 in returns_df and asset2 in returns_df else 0.0
                        correlation_matrix[asset1][asset2] = np.nan_to_num(round(corr, 2), nan=0.0)

            # Annualized risk-return
            annualized_risk_return = {
                'portfolio': {'Risco Anualizado': volatility, 'Retorno Anualizado': annualized_return},
            }
            for stock_metric in stock_metrics:
                annualized_risk_return[stock_metric.ticker] = {
                    'Risco Anualizado': stock_metric.volatility,
                    'Retorno Anualizado': stock_metric.annualized_return
                }

            # CDI performance
            cdi_performance_percentage = 0.0
            if not portfolio_relative.empty and not cdi_relative.empty:
                wallet_final_return = portfolio_relative.iloc[-1] if not portfolio_relative.empty else 0.0
                cdi_final_return = cdi_relative.iloc[-1] if not cdi_relative.empty else 0.0
                cdi_performance_percentage = (wallet_final_return / cdi_final_return * 100) if cdi_final_return != 0 else 0.0

            logging.info(f"Calculated metrics for wallet {wallet_id}: Total Value={total_value}, Total Return={total_return}%, Annualized Return={annualized_return}%, Volatility={volatility}%, Sharpe={sharpe_ratio}, Treynor={treynor_ratio}, Sortino={sortino_ratio}, Alpha={jensen_alpha}%, Tracking Error={tracking_error}%, CDI Performance={cdi_performance_percentage}%, Portfolio Beta={portfolio_beta}")
            return WalletMetrics(
                total_value=np.nan_to_num(total_value, nan=0.0),
                total_return=np.nan_to_num(total_return, nan=0.0),
                annualized_return=np.nan_to_num(annualized_return, nan=0.0),
                volatility=np.nan_to_num(volatility, nan=0.0),
                sharpe_ratio=np.nan_to_num(sharpe_ratio, nan=0.0),
                treynor_ratio=np.nan_to_num(treynor_ratio, nan=0.0),
                sortino_ratio=np.nan_to_num(sortino_ratio, nan=0.0),
                jensen_alpha=np.nan_to_num(jensen_alpha, nan=0.0),
                tracking_error=np.nan_to_num(tracking_error, nan=0.0),
                wallet_series=wallet_series,
                stock_metrics=stock_metrics,
                cdi_series=cdi_series,
                ibovespa_series=ibov_series,
                correlation_matrix=correlation_matrix,
                last_update=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),  # 2025-07-05 13:49:00
                annualized_risk_return=annualized_risk_return,
                cdi_performance_percentage=round(cdi_performance_percentage, 2),
                portfolio_beta=round(portfolio_beta, 2) if portfolio_beta is not None else None
            )

        except Exception as e:
            logging.error(f"Error calculating wallet metrics for {wallet_id}: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Error calculating wallet metrics: {str(e)}")

    @staticmethod
    async def get_current_stock_price(company_name: str, preferred_ticker: Optional[str] = None) -> Optional[StockPrice]:
        """Fetch the real-time stock price for a company."""
        try:
            logging.info(f"Fetching stock price for company: {company_name}, preferred_ticker: {preferred_ticker}")
            code_cvm, tickers, resolved_company_name = await AnalysisService.resolve_ticker(company_name, preferred_ticker)

            valid_ticker = None
            current_price = None
            for ticker in tickers:
                try:
                    logging.info(f"Attempting to fetch real-time price for ticker: {ticker}")
                    @backoff.on_exception(backoff.expo, Exception, max_tries=5, max_time=60)
                    def fetch_price():
                        asset = yf.Ticker(ticker)
                        if hasattr(asset, 'fast_info') and 'lastPrice' in asset.fast_info:
                            return round(float(asset.fast_info['lastPrice']), 2)
                        price_data = asset.info.get('regularMarketPrice')
                        if price_data is not None:
                            return round(float(price_data), 2)
                        raise ValueError(f"No price data available for {ticker}")
                    current_price = fetch_price()
                    valid_ticker = ticker
                    break
                except Exception as e:
                    logging.warning(f"Failed to fetch real-time price for {ticker}: {str(e)}")
                    if ticker == preferred_ticker:
                        logging.error(f"Preferred ticker {preferred_ticker} failed, stopping attempts")
                        return None
                    continue

            if valid_ticker is None or current_price is None:
                logging.error(f"No valid real-time price data for any tickers of {company_name}: {tickers}")
                return None

            currency = "BRL"
            logging.info(f"Real-time price for {valid_ticker}: {current_price} {currency}")
            return StockPrice(
                ticker=valid_ticker,
                current_price=current_price,
                currency=currency,
                last_update=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            )
        except Exception as e:
            logging.error(f"Error fetching stock price for {company_name}: {str(e)}\n{traceback.format_exc()}")
            return None

    @staticmethod
    async def get_historical_prices(company_name: str, period: str = "1y", preferred_ticker: Optional[str] = None) -> List[HistoricalPrice]:
        """Fetch historical closing prices for a company."""
        try:
            logging.info(f"Fetching historical prices for company: {company_name}, period: {period}, preferred_ticker: {preferred_ticker}")
            code_cvm, tickers, resolved_company_name = await AnalysisService.resolve_ticker(company_name, preferred_ticker)

            period_map = {
                "1mo": "1mo",
                "3mo": "3mo",
                "6mo": "6mo",
                "1y": "1y",
                "2y": "2y",
                "5y": "5y"
            }
            yf_period = period_map.get(period, "1y")

            valid_ticker = None
            historical_data = None
            for ticker in tickers:
                try:
                    logging.info(f"Attempting to fetch historical prices for ticker: {ticker}")
                    @backoff.on_exception(backoff.expo, Exception, max_tries=5, max_time=60)
                    def fetch_history():
                        data = yf.Ticker(ticker).history(period=yf_period, interval="1d")['Close']
                        if data.empty:
                            raise ValueError(f"Empty historical data for {ticker}")
                        return data
                    historical_data = fetch_history()
                    historical_data.index = historical_data.index.tz_localize(None)
                    valid_ticker = ticker
                    break
                except Exception as e:
                    logging.warning(f"Failed to fetch historical prices for {ticker}: {str(e)}")
                    if ticker == preferred_ticker:
                        logging.error(f"Preferred ticker {preferred_ticker} failed, stopping attempts")
                        return []
                    continue

            if valid_ticker is None or historical_data is None or historical_data.empty:
                logging.error(f"No valid historical data for any tickers of {company_name}: {tickers}")
                return []

            prices = [
                HistoricalPrice(
                    date=index.strftime('%Y-%m-%d'),
                    close=round(float(row), 2)
                )
                for index, row in historical_data.items()
            ]

            logging.info(f"Fetched {len(prices)} historical price records for {valid_ticker}")
            return prices
        except Exception as e:
            logging.error(f"Error fetching historical prices for {company_name}: {str(e)}\n{traceback.format_exc()}")
            return []
        
    @staticmethod
    async def calculate_kd_ke_wacc(
        company_name: str,
        preferred_ticker: Optional[str] = None,
        rf: float = 6.05,
        rm: float = 12.26,
        country_risk: float = 2.28,
        inflation_usa: float = 2.4,
        inflation_brl: float = 5.18,
        ir: float = 0.34
    ) -> Dict[str, float]:
        try:
            today = datetime.now()
            years = [today.year - i for i in range(5)]
            kd_list = []
            po_last_year = 0.0
            equity_last_year = 0.0
            df_last_year = 0.0

            for year in years:
                try:
                    bpp_data = await DataService.get_financial_data("BPP", company_name, year) or []
                    dre_data = await DataService.get_financial_data("DRE", company_name, year) or []

                    # Parse components
                    def get_val(data, code, allow_partial=False):
                        for d in data:
                            if (allow_partial and d.CD_CONTA.startswith(code)) or d.CD_CONTA == code:
                                return d.VL_CONTA
                        return 0.0

                    # ST + LT obligations (po)
                    pc = sum([
                        get_val(bpp_data, "2.01.04.01"),  # ST Loans
                        get_val(bpp_data, "2.01.04.02"),  # ST Debentures
                        get_val(bpp_data, "2.01.04.03")   # ST Lease Financing
                    ])
                    pnc = sum([
                        get_val(bpp_data, "2.02.04.01"),  # LT Loans
                        get_val(bpp_data, "2.02.04.02"),  # LT Debentures
                        get_val(bpp_data, "2.02.04.03")   # LT Lease Financing
                    ])
                    po = pc + pnc
                    df = get_val(dre_data, "3.06.02", allow_partial=True)  # Financial Debt

                    if po > 0:
                        kd = df / po
                        kd_list.append(kd)

                    if year == today.year - 1:
                        po_last_year = po
                        equity_last_year = get_val(bpp_data, "2.03")
                        df_last_year = df

                except Exception as e:
                    logging.warning(f"Skipping year {year} for {company_name}: {e}")
                    continue

            if not kd_list or po_last_year == 0 or equity_last_year == 0:
                raise ValueError("Insufficient data to compute Kd or WACC")

            # STEP 2: CAPM - Cost of Equity
            beta_5y_metrics = await AnalysisService.calculate_beta(company_name, period="5y", preferred_ticker=preferred_ticker)
            beta_5y = beta_5y_metrics.Beta if beta_5y_metrics else 1.0  # Default fallback

            risk_premium = rm - rf
            ke = rf + beta_5y * risk_premium + country_risk
            ke_usa = ((1 + ke / 100) / (1 + inflation_usa / 100)) - 1
            ke_brl = ((1 + ke_usa) * (1 + inflation_brl / 100)) - 1

            # STEP 3: WACC
            kd_5y = np.mean(kd_list)
            wacc = (
                (kd_5y * (po_last_year / (equity_last_year + po_last_year)) * (1 - ir)) +
                (ke_brl * (equity_last_year / (equity_last_year + po_last_year)))
            ) * 100  # Convert to %

            return {
                "Kd_5y": round(kd_5y * 100, 2),
                "Beta_5y": round(beta_5y, 2),
                "Ke_BRL": round(ke_brl * 100, 2),
                "WACC": round(wacc, 2)
            }

        except Exception as e:
            logging.error(f"Error in WACC calculation for {company_name}: {e}")
            return {}
