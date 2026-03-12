import json
from typing import List, Optional, Dict
from pydantic import BaseModel
from pathlib import Path
import logging
import re
import traceback
from fastapi import HTTPException

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('backend.log')
    ]
)

class FinancialData(BaseModel):
    CD_CONTA: str
    DS_CONTA: str
    VL_CONTA: float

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
    FRE_BASE_PATH = Path(r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\backend\data\FRE")

    @staticmethod
    def get_capital_social_file(year: int) -> Path:
        """Construct the file path for fre_cia_aberta_capital_social_<year>.json."""
        return DataService.FRE_BASE_PATH / str(year) / f"fre_cia_aberta_capital_social_{year}.json"

    @staticmethod
    def normalize_company_name(name: str) -> str:
        """Normalize company name by removing common suffixes and extra spaces, and converting to uppercase."""
        if not name or not isinstance(name, str):
            logging.warning(f"Invalid company name for normalization: {name}")
            return ""
        suffixes = [
            r'\s*s\.?a\.?\s*',  # Matches "SA", "S.A.", "S A", "S.A", etc.
            r'\s*s/a\s*',       # Matches "S/A"
            r'\s*sa\s*',        # Matches "sa" or " SA"
            r'\s*inc\.?\s*',    # Matches "Inc" or "Inc."
            r'\s*ltd\.?a?\s*',  # Matches "Ltd" or "Ltda"
        ]
        normalized = name.strip()
        for suffix in suffixes:
            normalized = re.sub(suffix, '', normalized, flags=re.IGNORECASE)
        return ' '.join(normalized.split()).upper()

    @staticmethod
    def load_ticker_map() -> dict[str, list[str]]:
        """Load mapping from codeCVM to list of Yahoo Finance tickers from ticker_b3.json."""
        try:
            logging.info(f"Loading ticker map from {DataService.TICKER_FILE}")
            if not DataService.TICKER_FILE.exists():
                logging.error(f"Ticker file does not exist: {DataService.TICKER_FILE}")
                raise HTTPException(status_code=500, detail=f"Ticker file not found: {DataService.TICKER_FILE}")
            
            with open(DataService.TICKER_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            if not isinstance(data, list):
                logging.error(f"Invalid ticker_b3.json format: Expected list, got {type(data)}")
                raise HTTPException(status_code=500, detail="Invalid ticker_b3.json format: Expected list")
            
            ticker_map = {}
            default_suffixes = ["3.SA", "4.SA", "11.SA"]
            for index, item in enumerate(data):
                try:
                    code_cvm = str(item.get("codeCVM", ""))
                    issuing_company = str(item.get("issuingCompany", ""))
                    preferred_ticker = str(item.get("preferredTicker", "")) if item.get("preferredTicker") else None
                    
                    if not code_cvm or not issuing_company:
                        logging.warning(f"Skipping invalid ticker entry at index {index}: {item}")
                        continue
                    
                    tickers = [f"{issuing_company}{suffix}" for suffix in default_suffixes]
                    if preferred_ticker:
                        tickers = [t for t in tickers if t != preferred_ticker]
                        tickers.insert(0, preferred_ticker)
                    
                    ticker_map[code_cvm] = tickers
                    logging.debug(f"Mapped CVM code {code_cvm} to tickers: {tickers}")
                except Exception as e:
                    logging.error(f"Error processing ticker entry at index {index}: {str(e)}\n{traceback.format_exc()}")
                    continue
            
            logging.info(f"Loaded {len(ticker_map)} ticker mappings")
            return ticker_map
        except json.JSONDecodeError as e:
            logging.error(f"JSON decode error in ticker_b3.json: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"JSON decode error in ticker_b3.json: {str(e)}")
        except Exception as e:
            logging.error(f"Failed to load ticker_b3.json: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Failed to load ticker_b3.json: {str(e)}")

    @staticmethod
    async def get_financial_data(statement_type: str, company_name: str, year: int) -> list[FinancialData]:
        statement_folder = {
            "BPA": "BPA",
            "BPP": "BPP",
            "DRE": "DRE"
        }.get(statement_type.upper())
        if not statement_folder:
            logging.error(f"Invalid statement type: {statement_type}")
            raise ValueError("Invalid statement type. Use BPA, BPP, or DRE")

        file_name = f"dfp_cia_aberta_{statement_type.upper()}_con_{year}.json"
        file_path = DataService.BASE_DATA_PATH / statement_folder / file_name

        logging.info(f"Attempting to load financial data from {file_path}")
        if not file_path.exists():
            logging.error(f"File not found: {file_path}")
            raise FileNotFoundError(f"File {file_path} does not exist")

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                logging.info(f"Reading JSON file: {file_path}")
                data = json.load(f)
                logging.info(f"Loaded {len(data)} records from {file_path}")
                company_names = sorted(set(item["DENOM_CIA"] for item in data if "DENOM_CIA" in item))
                logging.info(f"Available companies in {file_path}: {company_names}")
        except json.JSONDecodeError as e:
            logging.error(f"JSON decode error for {file_path}: {e}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"JSON decode error for {file_path}: {str(e)}")
        except Exception as e:
            logging.error(f"Error reading {file_path}: {e}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Error reading {file_path}: {str(e)}")

        code_cvm = await DataService.get_code_cvm(company_name)
        normalized_company = DataService.normalize_company_name(company_name)
        logging.info(f"Filtering data for company: {company_name} (codeCVM: {code_cvm}, normalized: {normalized_company}), year: {year}")
        
        filtered_data = []
        if code_cvm:
            filtered_data = [
                {
                    "CD_CONTA": str(item["CD_CONTA"]),
                    "DS_CONTA": item["DS_CONTA"].encode("utf-8").decode("utf-8"),
                    "VL_CONTA": float(item["VL_CONTA"]) * 1000
                }
                for item in data
                if str(item.get("CD_CVM")) == code_cvm
                and item["DT_REFER"].startswith(str(year))
                and item["ORDEM_EXERC"] == "ÚLTIMO"
            ]
        
        if not filtered_data:
            logging.info(f"No data found using codeCVM, falling back to normalized name: {normalized_company}")
            filtered_data = [
                {
                    "CD_CONTA": str(item["CD_CONTA"]),
                    "DS_CONTA": item["DS_CONTA"].encode("utf-8").decode("utf-8"),
                    "VL_CONTA": float(item["VL_CONTA"]) * 1000
                }
                for item in data
                if DataService.normalize_company_name(item["DENOM_CIA"]) == normalized_company
                and item["DT_REFER"].startswith(str(year))
                and item["ORDEM_EXERC"] == "ÚLTIMO"
            ]

        logging.info(f"Found {len(filtered_data)} matching records")
        if not filtered_data:
            logging.warning(f"No data found for {company_name} in {year} for {statement_type}")
            raise ValueError(f"No data found for {company_name} in {year} for {statement_type}")

        try:
            return [FinancialData(**item) for item in filtered_data]
        except Exception as e:
            logging.error(f"Error creating FinancialData objects: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Error processing financial data: {str(e)}")

    @staticmethod
    async def get_company_info(company_name: str) -> Optional[CompanyInfo]:
        """Fetch company information from cad_cia_aberta.json by CD_CVM or DENOM_COMERC."""
        file_path = DataService.COMPANY_INFO_FILE
        logging.info(f"Loading company info from {file_path}")
        if not file_path.exists():
            logging.error(f"File not found: {file_path}")
            raise FileNotFoundError(f"File {file_path} does not exist")

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                logging.info(f"Loaded {len(data)} company records")
                company_names = sorted(set(item.get("DENOM_COMERC", "") for item in data))
                logging.info(f"Available companies in {file_path}: {company_names}")
        except json.JSONDecodeError as e:
            logging.error(f"JSON decode error: {e}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"JSON decode error for {file_path}: {str(e)}")
        except Exception as e:
            logging.error(f"Error reading {file_path}: {e}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Error reading {file_path}: {str(e)}")

        code_cvm = await DataService.get_code_cvm(company_name)
        normalized_company = DataService.normalize_company_name(company_name)
        logging.info(f"Searching for company: {company_name} (codeCVM: {code_cvm}, normalized: {normalized_company})")

        company_record = None
        if code_cvm:
            company_record = next(
                (item for item in data if str(item.get("CD_CVM")) == code_cvm),
                None
            )
        
        if not company_record:
            logging.info(f"No company found using codeCVM, falling back to normalized name: {normalized_company}")
            company_record = next(
                (item for item in data if DataService.normalize_company_name(item.get("DENOM_COMERC", "")) == normalized_company),
                None
            )

        if not company_record:
            logging.warning(f"No company found with name: {company_name}")
            raise ValueError(f"No company found with name: {company_name}")

        logging.info(f"Found company info for {company_name}")
        try:
            return CompanyInfo(**{k: str(v) if v is not None else "" for k, v in company_record.items()})
        except Exception as e:
            logging.error(f"Error creating CompanyInfo object: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Error processing company info: {str(e)}")

    @staticmethod
    async def get_all_companies() -> List[str]:
        """Return a list of issuingCompany values from ticker_b3.json."""
        try:
            logging.info(f"Loading issuing companies from {DataService.TICKER_FILE}")
            if not DataService.TICKER_FILE.exists():
                logging.error(f"Ticker file does not exist: {DataService.TICKER_FILE}")
                raise HTTPException(status_code=500, detail=f"Ticker file not found: {DataService.TICKER_FILE}")
            
            with open(DataService.TICKER_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            if not isinstance(data, list):
                logging.error(f"Invalid ticker_b3.json format: Expected list, got {type(data)}")
                raise HTTPException(status_code=500, detail="Invalid ticker_b3.json format: Expected list")
            
            companies = []
            invalid_entries = []
            for index, item in enumerate(data):
                try:
                    issuing_company = str(item.get("issuingCompany", ""))
                    code_cvm = str(item.get("codeCVM", ""))
                    
                    if issuing_company and code_cvm:
                        if issuing_company not in companies:
                            companies.append(issuing_company)
                            logging.debug(f"Added issuingCompany at index {index}: {issuing_company} (CVM: {code_cvm})")
                    else:
                        invalid_entries.append({"index": index, "entry": item})
                        logging.warning(f"Skipping invalid entry at index {index}: {item}")
                except Exception as e:
                    invalid_entries.append({"index": index, "entry": item})
                    logging.error(f"Error processing entry at index {index}: {str(e)}\n{traceback.format_exc()}")
                    continue
            
            logging.info(f"Retrieved {len(companies)} unique issuing companies")
            if invalid_entries:
                logging.warning(f"Skipped {len(invalid_entries)} invalid entries")
            if not companies:
                logging.warning(f"No valid issuing companies found in {DataService.TICKER_FILE}")
            
            return sorted(companies)
        except json.JSONDecodeError as e:
            logging.error(f"JSON decode error in ticker_b3.json: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"JSON decode error in ticker_b3.json: {str(e)}")
        except Exception as e:
            logging.error(f"Failed to load issuing companies from ticker_b3.json: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Failed to load companies: {str(e)}")

    @staticmethod
    async def get_code_cvm(search_term: str) -> Optional[str]:
        """Resolve a search term (issuingCompany or companyName) to the codeCVM."""
        try:
            logging.info(f"Resolving codeCVM for search term: {search_term}")
            if not DataService.TICKER_FILE.exists():
                logging.error(f"Ticker file does not exist: {DataService.TICKER_FILE}")
                raise HTTPException(status_code=500, detail=f"Ticker file not found: {DataService.TICKER_FILE}")
            
            with open(DataService.TICKER_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            if not isinstance(data, list):
                logging.error(f"Invalid ticker_b3.json format: Expected list, got {type(data)}")
                raise HTTPException(status_code=500, detail="Invalid ticker_b3.json format: Expected list")
            
            search_term_upper = str(search_term).strip().upper()
            for index, item in enumerate(data):
                try:
                    company_name = str(item.get("companyName", ""))
                    issuing_company = str(item.get("issuingCompany", "")).upper()
                    code_cvm = str(item.get("codeCVM", ""))
                    
                    if not (company_name and issuing_company and code_cvm):
                        logging.warning(f"Skipping invalid entry at index {index} in get_code_cvm: {item}")
                        continue
                    
                    if (issuing_company == search_term_upper or
                        DataService.normalize_company_name(company_name) == DataService.normalize_company_name(search_term)):
                        logging.debug(f"Found codeCVM {code_cvm} for search term: {search_term}")
                        return code_cvm
                except Exception as e:
                    logging.error(f"Error processing entry at index {index} in get_code_cvm: {str(e)}\n{traceback.format_exc()}")
                    continue
            
            logging.warning(f"No codeCVM found for search term: {search_term}")
            return None
        except json.JSONDecodeError as e:
            logging.error(f"JSON decode error in ticker_b3.json: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"JSON decode error in ticker_b3.json: {str(e)}")
        except Exception as e:
            logging.error(f"Failed to resolve codeCVM for {search_term}: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Failed to resolve codeCVM: {str(e)}")

    @staticmethod
    async def get_total_shares(company_name: str, year: int = 2024) -> Optional[int]:
        """Fetch the total number of shares (Quantidade_Total_Acoes) from fre_cia_aberta_capital_social_<year>.json."""
        file_path = DataService.get_capital_social_file(year)
        logging.info(f"Loading total shares from {file_path} for company: {company_name}, year: {year}")
        
        if not file_path.exists():
            logging.error(f"File not found: {file_path}")
            return None  # Return None instead of raising an error to allow fallback for other years

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                logging.info(f"Loaded {len(data)} capital social records for year {year}")
        except json.JSONDecodeError as e:
            logging.error(f"JSON decode error: {e}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"JSON decode error for {file_path}: {str(e)}")
        except Exception as e:
            logging.error(f"Error reading {file_path}: {e}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Error reading {file_path}: {str(e)}")

        code_cvm = await DataService.get_code_cvm(company_name)
        normalized_company = DataService.normalize_company_name(company_name)
        logging.info(f"Searching total shares for company: {company_name} (codeCVM: {code_cvm}, normalized: {normalized_company})")

        # Try matching by codeCVM and CNPJ_CIA (via company info)
        company_info = None
        if code_cvm:
            try:
                company_info = await DataService.get_company_info(company_name)
            except ValueError:
                logging.info(f"No company info found for {company_name}, proceeding with name normalization")
        
        cnpj_cia = company_info.CNPJ_CIA if company_info else None
        share_record = None
        
        if cnpj_cia:
            share_record = next(
                (item for item in data if item.get("CNPJ_Companhia") == cnpj_cia and str(item.get("Year")) == str(year)),
                None
            )
        
        if not share_record and code_cvm:
            # Fallback to matching by normalized company name
            share_record = next(
                (item for item in data if DataService.normalize_company_name(item.get("Nome_Companhia", "")) == normalized_company and str(item.get("Year")) == str(year)),
                None
            )

        if not share_record:
            logging.warning(f"No share data found for {company_name} in {year}")
            return None

        try:
            total_shares = int(share_record["Quantidade_Total_Acoes"])
            logging.info(f"Found total shares for {company_name}: {total_shares}")
            return total_shares
        except (KeyError, ValueError) as e:
            logging.error(f"Error parsing total shares for {company_name}: {str(e)}\n{traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Error processing total shares: {str(e)}")