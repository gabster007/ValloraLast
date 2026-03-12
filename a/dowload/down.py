import requests
import pandas as pd
import zipfile
import io
import os
import logging
from datetime import datetime
from tqdm import tqdm

# Configurar logging
logging.basicConfig(level=logging.INFO)

# Configuration
BASE_URL = "https://dados.cvm.gov.br/dados/"
DATA_DIR = "./data"  # Directory to store extracted CSV files
CURRENT_YEAR = datetime.now().year + 1  # 2026, since today is 2025

# Define the data packs to download (DFP data including BPA, BPP, DRE, Cadastro de cias abertas)
DATA_PACKS = [
    {"path": "CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_{year}.zip", "start_year": 2010, "is_zip": True},
    {"path": "CIA_ABERTA/CAD/DADOS/cad_cia_aberta.csv", "start_year": None, "is_zip": False},
]

def generate_file_list():
    files = []
    for pack in DATA_PACKS:
        if "{year}" in pack["path"]:
            for year in range(pack["start_year"], CURRENT_YEAR + 1):
                files.append({"url": pack["path"].format(year=year), "is_zip": pack["is_zip"]})
        else:
            files.append({"url": pack["path"], "is_zip": pack["is_zip"]})
    return files

def stream_file(url):
    logging.info(f"Downloading {url}...")
    try:
        response = requests.get(BASE_URL + url, stream=True, timeout=10)
        response.raise_for_status()
        return response.content
    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to download {url}: {e}")
        return None

def extract_zip_content(content, base_name, year):
    # Ensure the data directory exists
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)
    
    expected_files = {
        f"dfp_cia_aberta_BPA_con_{year}.csv": False,
        f"dfp_cia_aberta_BPP_con_{year}.csv": False,
        f"dfp_cia_aberta_DRE_con_{year}.csv": False,
    }
    
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zip_ref:
            # Log all files in the ZIP
            zip_files = zip_ref.namelist()
            logging.info(f"Files in {base_name}.zip: {zip_files}")
            
            for file_name in zip_files:
                if file_name.endswith(".csv") and ("BPA_con" in file_name or "BPP_con" in file_name or "DRE_con" in file_name):
                    # Extract BPA, BPP, and DRE CSV files
                    output_path = os.path.join(DATA_DIR, file_name.split('/')[-1])
                    with zip_ref.open(file_name) as zip_file, open(output_path, 'wb') as f:
                        f.write(zip_file.read())
                    logging.info(f"Extracted {file_name} to {output_path}")
                    # Mark the file as found
                    expected_files[output_path.split('/')[-1]] = True
    
    except zipfile.BadZipFile:
        logging.error(f"Error: {base_name} is not a valid ZIP file")
    
    # Check for missing files
    for file_name, found in expected_files.items():
        if not found:
            logging.warning(f"Expected file {file_name} not found in {base_name}.zip")

def download_and_extract_file(file):
    url = file["url"]
    year = url.split('_')[-1].replace('.zip', '')  # Extract year from URL
    content = stream_file(url)
    if content:
        base_name = url.split("/")[-1].replace(".zip", "")
        if file["is_zip"]:
            extract_zip_content(content, base_name, year)
        else:
            # For non-zip files (not used in this case, but kept for completeness)
            output_path = os.path.join(DATA_DIR, base_name + ".csv")
            with open(output_path, 'wb') as f:
                f.write(content)
            logging.info(f"Saved {base_name}.csv to {output_path}")

def download_all_files():
    files_to_process = generate_file_list()
    for i, file in enumerate(tqdm(files_to_process, desc="Processing files")):
        logging.info(f"Processing file {i + 1}/{len(files_to_process)}: {file['url']}")
        download_and_extract_file(file)

if __name__ == "__main__":
    download_all_files()