import re
import logging
from typing import Dict, List
from pydantic import BaseModel
from ..services.data_service import DataService, FinancialData
import httpx
from dotenv import load_dotenv
import os
import json
import asyncio

# carregar variáveis de ambiente do arquivo .env (senhas, chaves de API, etc.)
env_path = r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\backend\.env"
load_dotenv(dotenv_path=env_path)

# Configurar logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class ChatResponse(BaseModel):
    response: str

class ChatSession:
    def __init__(self):
        self.history: List[Dict[str, str]] = []

    def add_message(self, role: str, content: str):
        self.history.append({"role": role, "content": content})

    def get_history(self) -> List[Dict[str, str]]:
        return self.history

# In-memory session store (replace with database for production)
sessions: Dict[str, ChatSession] = {}

class ChatbotService:
    OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")  # Load from .env

    # Mapping for common company names to official names (arrumar)
    COMPANY_NAME_MAPPING = {
        "petrobras": "PETROLEO BRASILEIRO S.A. PETROBRAS",
        "petrobrás": "PETROLEO BRASILEIRO S.A. PETROBRAS",
        "vale": "VALE",
        "klabin": "KLABIN"
    }

    @staticmethod
    def map_company_name(name: str) -> str:
        """Map common company names to official names."""
        normalized = name.strip().lower()
        return ChatbotService.COMPANY_NAME_MAPPING.get(normalized, name)

    @staticmethod
    async def process_query(session_id: str, query: str) -> ChatResponse:
        """Process a user query and return a text response."""
        if not ChatbotService.OPENAI_API_KEY:
            logging.error("OpenAI API key not found in environment variables")
            raise ValueError("OpenAI API key not configured")

        # Get or create session
        if session_id not in sessions:
            sessions[session_id] = ChatSession()
        session = sessions[session_id]

        # Add user query to history
        session.add_message("user", query)
        logging.info(f"Processing query: session_id={session_id}, query={query}")

        # Parse query for financial data request
        match = re.search(
            r"Qual foi o\s*(.+?)\s*(?:da|de)\s*(.+?)\s*(?:no ano\s*(?:de)?\s*|\(?\s*)(\d{4})\s*\)?",
            query,
            re.IGNORECASE
        )

        if match:
            ds_conta_query, company, year = match.group(1).strip(), match.group(2).strip(), match.group(3).strip()
            mapped_company = ChatbotService.map_company_name(company)
            normalized_company = DataService.normalize_company_name(mapped_company)
            logging.info(f"Financial query: ds_conta={ds_conta_query}, company={normalized_company}, year={year}")
            found = False
            response = ""

            for balance_type in ["BPA", "BPP"]:
                try:
                    logging.info(f"Fetching data for {balance_type} of {normalized_company} ({year})")
                    data = await DataService.get_financial_data(balance_type, normalized_company, int(year))
                    logging.info(f"Received {len(data)} data items for {balance_type}")
                    for item in data:
                        if ds_conta_query.lower() in item.DS_CONTA.lower():
                            value = item.VL_CONTA
                            ds_conta = item.DS_CONTA
                            response = f"O {ds_conta} da {company} em {year} foi R$ {value:,.2f} mil ({balance_type})"
                            found = True
                            logging.info(f"Found matching data: {ds_conta} = {value}")
                            break
                    if found:
                        break
                except Exception as e:
                    logging.warning(f"Error fetching financial data for {balance_type} of {mapped_company} ({year}): {str(e)}")

            if not found:
                response = f"Dados não encontrados para '{ds_conta_query}' da '{company}' em {year}. Verifique o nome da empresa, a conta ou os dados disponíveis."
                logging.info(f"No data found for financial query")

            session.add_message("assistant", response)
            return ChatResponse(response=response)

        # Fallback to OpenAI API for general queries
        try:
            logging.info(f"Processing general query: {query}")
            async with httpx.AsyncClient(timeout=30.0) as client:
                request_body = {
                    "model": "gpt-4o-mini",
                    "messages": [
                        {"role": "user", "content": query}
                    ],
                    "max_tokens": 500
                }
                logging.info(f"Sending OpenAI request: {json.dumps(request_body, ensure_ascii=False)}")
                response = await client.post(
                    ChatbotService.OPENAI_API_URL,
                    headers={
                        "Authorization": f"Bearer {ChatbotService.OPENAI_API_KEY}",
                        "Content-Type": "application/json",
                        "Accept": "application/json"
                    },
                    json=request_body
                )
                # Log status and headers
                logging.info(f"OpenAI response status: {response.status_code}")
                logging.info(f"OpenAI response headers: {dict(response.headers)}")
                # Log raw response text
                raw_response = response.text
                logging.info(f"OpenAI raw response: {raw_response}")
                try:
                    response_data = json.loads(raw_response)
                except json.JSONDecodeError as json_err:
                    logging.error(f"JSON decode error in OpenAI response: {raw_response}")
                    raise ValueError(f"Erro ao processar resposta do ChatGPT: Resposta inválida - {raw_response}")
                logging.info(f"OpenAI parsed response: {json.dumps(response_data, ensure_ascii=False)}")
                if not isinstance(response_data, dict) or "choices" not in response_data or not response_data["choices"]:
                    logging.error(f"Invalid OpenAI response structure: {response_data}")
                    raise ValueError(f"Erro ao processar resposta do ChatGPT: Estrutura inválida - {response_data}")
                ai_response = response_data["choices"][0]["message"]["content"]
                session.add_message("assistant", ai_response)
                return ChatResponse(response=ai_response + " (Fonte: ChatGPT)")
        except httpx.HTTPStatusError as e:
            error_detail = e.response.text if e.response else str(e)
            logging.error(f"OpenAI API HTTP error: {e.response.status_code} - {error_detail}")
            raise ValueError(f"Erro ao consultar ChatGPT: {error_detail}")
        except httpx.RequestError as e:
            logging.error(f"OpenAI API request error: {str(e)}")
            raise ValueError(f"Erro de conexão com ChatGPT: {str(e)}")
        except Exception as e:
            logging.error(f"Unexpected error in OpenAI API call: {str(e)}")
            raise ValueError(f"Erro inesperado ao consultar ChatGPT: {str(e)}")