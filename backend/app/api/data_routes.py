from fastapi import APIRouter, HTTPException
from typing import List
from ..services.data_service import DataService, FinancialData, CompanyInfo
import logging
import traceback

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('backend.log')
    ]
)

router = APIRouter(prefix="/api", tags=["financials"])

@router.get("/financials/{statement_type}/{company_name}/{year}", response_model=List[FinancialData])
async def get_financial_data(statement_type: str, company_name: str, year: int):
    try:
        data = await DataService.get_financial_data(statement_type, company_name, year)
        logging.info(f"Returning {len(data)} financial records for {company_name} ({statement_type}, {year})")
        return data
    except ValueError as e:
        logging.warning(f"ValueError in get_financial_data: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except FileNotFoundError as e:
        logging.error(f"FileNotFoundError in get_financial_data: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logging.error(f"Error in get_financial_data: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/companies", response_model=List[str])
async def get_companies():
    try:
        companies = await DataService.get_all_companies()
        logging.info(f"Returning {len(companies)} issuing companies from /api/companies")
        return companies
    except Exception as e:
        logging.error(f"Error in get_companies endpoint: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch companies: {str(e)}")

@router.get("/company_info/{company_name}", response_model=CompanyInfo)
async def get_company_info(company_name: str):
    try:
        data = await DataService.get_company_info(company_name)
        logging.info(f"Returning company info for {company_name}")
        return data
    except ValueError as e:
        logging.warning(f"ValueError in get_company_info: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except FileNotFoundError as e:
        logging.error(f"FileNotFoundError in get_company_info: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logging.error(f"Error in get_company_info: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")