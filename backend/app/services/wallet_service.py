from pydantic import BaseModel
from typing import List, Optional
import json
from pathlib import Path
import logging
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

class Stock(BaseModel):
    ticker: str
    quantity: float
    purchase_price: float
    purchase_date: Optional[str] = None  # ISO format, e.g., "2024-06-01"

class Wallet(BaseModel):
    id: str
    name: str
    stocks: List[Stock]

class WalletService:
    WALLET_FILE = Path(r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\backend\data\wallets\wallets.json")

    @staticmethod
    def ensure_wallet_file():
        """Ensure the wallet file exists."""
        if not WalletService.WALLET_FILE.exists():
            WalletService.WALLET_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(WalletService.WALLET_FILE, "w", encoding="utf-8") as f:
                json.dump([], f)
            logging.info(f"Created wallet file at {WalletService.WALLET_FILE}")

    @staticmethod
    def get_wallet(wallet_id: str) -> Optional[Wallet]:
        """Retrieve a wallet by ID."""
        try:
            WalletService.ensure_wallet_file()
            with open(WalletService.WALLET_FILE, "r", encoding="utf-8") as f:
                wallets = json.load(f)
            for wallet_data in wallets:
                if wallet_data["id"] == wallet_id:
                    return Wallet(**wallet_data)
            logging.warning(f"Wallet ID {wallet_id} not found")
            return None
        except Exception as e:
            logging.error(f"Error retrieving wallet {wallet_id}: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error retrieving wallet: {str(e)}")

    @staticmethod
    def create_wallet(wallet_id: str, wallet_name: str) -> Wallet:
        """Create a new wallet."""
        try:
            WalletService.ensure_wallet_file()
            with open(WalletService.WALLET_FILE, "r+", encoding="utf-8") as f:
                wallets = json.load(f)
                if any(w["id"] == wallet_id for w in wallets):
                    logging.error(f"Wallet ID {wallet_id} already exists")
                    raise HTTPException(status_code=400, detail=f"Wallet ID {wallet_id} already exists")
                wallet = Wallet(id=wallet_id, name=wallet_name, stocks=[])
                wallets.append(wallet.dict())
                f.seek(0)
                json.dump(wallets, f, indent=2)
            logging.info(f"Created wallet {wallet_id}: {wallet_name}")
            return wallet
        except Exception as e:
            logging.error(f"Error creating wallet {wallet_id}: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error creating wallet: {str(e)}")

    @staticmethod
    def add_stock(wallet_id: str, stock: Stock) -> Wallet:
        """Add a stock to a wallet."""
        try:
            WalletService.ensure_wallet_file()
            with open(WalletService.WALLET_FILE, "r+", encoding="utf-8") as f:
                wallets = json.load(f)
                for wallet_data in wallets:
                    if wallet_data["id"] == wallet_id:
                        logging.debug(f"Adding stock to wallet {wallet_id}: {stock.dict()}")
                        wallet_data["stocks"].append(stock.dict())
                        f.seek(0)
                        json.dump(wallets, f, indent=2)
                        logging.info(f"Added stock {stock.ticker} to wallet {wallet_id}")
                        return Wallet(**wallet_data)
                logging.error(f"Wallet ID {wallet_id} not found")
                raise HTTPException(status_code=404, detail=f"Wallet ID {wallet_id} not found")
        except Exception as e:
            logging.error(f"Error adding stock to wallet {wallet_id}: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error adding stock: {str(e)}")