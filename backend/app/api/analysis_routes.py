from fastapi import APIRouter, Query, HTTPException, Form
from typing import Optional, Dict, List
from ..services.data_service import DataService
from ..services.analysis_service import AnalysisService, BetaMetrics, FinancialIndicator, StockPrice, HistoricalPrice, ValuationResult, WalletMetrics
from ..services.wallet_service import WalletService, Wallet, Stock
from ..services.profile_service import calculate_investor_profile
import logging
import traceback

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('backend.log')
    ]
)

router = APIRouter(prefix="/api", tags=["analysis"])

@router.get("/companies")
async def get_companies() -> List[str]:
    try:
        return await DataService.get_all_companies()
    except Exception as e:
        logging.error(f"Error fetching companies: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error fetching companies: {str(e)}")

@router.get("/company_info/{company_name}")
async def get_company_info(company_name: str):
    try:
        company_info = await DataService.get_company_info(company_name)
        try:
            code_cvm, tickers, resolved_name = await AnalysisService.resolve_ticker(company_name)
            return {
                **company_info.dict(),
                "tickers": tickers
            }
        except ValueError as e:
            logging.warning(f"Could not resolve tickers for {company_name}: {str(e)}")
            return {
                **company_info.dict(),
                "tickers": []
            }
    except Exception as e:
        logging.error(f"Error fetching company info for {company_name}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error fetching company info: {str(e)}")

@router.get("/financials/{statement_type}/{company_name}/{year}")
async def get_financials(statement_type: str, company_name: str, year: int):
    try:
        return await DataService.get_financial_data(statement_type, company_name, year)
    except Exception as e:
        logging.error(f"Error fetching financials for {company_name}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error fetching financials: {str(e)}")

@router.get("/indicators/{company_name}/{year}")
async def get_indicators(company_name: str, year: int) -> Dict[str, List[FinancialIndicator]]:
    try:
        data = await AnalysisService.calculate_indicators(company_name, year)
        return data
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logging.error(f"Error fetching indicators for {company_name}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error fetching indicators: {str(e)}")

@router.get("/beta/{company_name}/{period}")
async def get_beta(company_name: str, period: str, ticker: Optional[str] = Query(None)) -> Optional[BetaMetrics]:
    try:
        data = await AnalysisService.calculate_beta(company_name, period, ticker)
        return data
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logging.error(f"Error fetching beta for {company_name}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error fetching beta: {str(e)}")

@router.get("/stock_price/{company_name}")
async def get_stock_price(company_name: str, ticker: Optional[str] = Query(None)) -> Optional[StockPrice]:
    try:
        data = await AnalysisService.get_current_stock_price(company_name, ticker)
        return data
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logging.error(f"Error fetching stock price for {company_name}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error fetching stock price: {str(e)}")

@router.get("/historical_prices/{company_name}/{period}")
async def get_historical_prices(company_name: str, period: str = "1y", ticker: Optional[str] = Query(None)) -> List[HistoricalPrice]:
    try:
        data = await AnalysisService.get_historical_prices(company_name, period, ticker)
        return data
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logging.error(f"Error fetching historical prices for {company_name}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error fetching historical prices: {str(e)}")

@router.get("/valuation/{company_name}/{year}")
async def get_valuation(company_name: str, year: int) -> List[ValuationResult]:
    try:
        data = await AnalysisService.calculate_valuation(company_name, year)
        return data
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logging.error(f"Error fetching valuation for {company_name}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error fetching valuation: {str(e)}")

@router.post("/wallet/create/{wallet_id}/{name}")
async def create_wallet(wallet_id: str, name: str) -> Wallet:
    try:
        wallet = WalletService.create_wallet(wallet_id, name)
        return wallet
    except HTTPException as e:
        raise e
    except Exception as e:
        logging.error(f"Error creating wallet {wallet_id}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.post("/wallet/{wallet_id}/add_stock")
async def add_stock(wallet_id: str, stock: Stock) -> Wallet:
    try:
        wallet = WalletService.add_stock(wallet_id, stock)
        return wallet
    except HTTPException as e:
        raise e
    except Exception as e:
        logging.error(f"Error adding stock to wallet {wallet_id}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/wallet/{wallet_id}")
async def get_wallet(wallet_id: str) -> Wallet:
    try:
        wallet = WalletService.get_wallet(wallet_id)
        if not wallet:
            raise HTTPException(status_code=404, detail=f"Wallet ID {wallet_id} not found")
        return wallet
    except HTTPException as e:
        raise e
    except Exception as e:
        logging.error(f"Error fetching wallet {wallet_id}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/wallet/{wallet_id}/metrics/{period}")
async def get_wallet_metrics(wallet_id: str, period: str = "1y") -> WalletMetrics:
    try:
        metrics = await AnalysisService.calculate_wallet_metrics(wallet_id, period)
        return metrics
    except HTTPException as e:
        raise e
    except Exception as e:
        logging.error(f"Error fetching wallet metrics for {wallet_id}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.post("/investor-profile")
async def get_investor_profile(
    answers: str = Form(...)  # Expect a JSON string of answers [0-14]
):
    try:
        # Parse the answers string into a list of integers
        answers_list = [int(x) for x in answers.split(',')]
        if len(answers_list) != 15 or any(x < 0 or x > 3 for x in answers_list):
            return {"error": "Invalid answers format. Provide 15 integers (0-3) separated by commas."}

        # Calculate profile using the profile service
        profile = calculate_investor_profile(answers_list)
        return {"profile": profile}
    except ValueError as e:
        return {"error": str(e)}
    except Exception as e:
        logging.error(f"Error calculating investor profile: {str(e)}\n{traceback.format_exc()}")
        return {"error": f"Server error: {str(e)}"}