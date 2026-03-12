import requests
import pandas as pd
import zipfile
import io
import os
import logging
from datetime import datetime
from tqdm import tqdm
import json

# Configurar logging
logging.basicConfig(level=logging.INFO)

# Configuration
BASE_URL = "https://dados.cvm.gov.br/dados/"
DATA_DIR = r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\backend\data"  # Directory to store extracted CSV files
JSON_BASE_DIR = r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\backend\data\Clean_Data_Json"  # Base directory for JSON files
CURRENT_YEAR = datetime.now().year + 1  # 2026, since today is 2025

# Define output directories for JSON files
JSON_DIRS = {
    "BPA": os.path.join(JSON_BASE_DIR, "BPA"),
    "BPP": os.path.join(JSON_BASE_DIR, "BPP"),
    "DRE": os.path.join(JSON_BASE_DIR, "DRE"),
    "DFC": os.path.join(JSON_BASE_DIR, "DFC"),
    "DVA": os.path.join(JSON_BASE_DIR, "DVA"),
    "cad_cia_aberta": os.path.join(JSON_BASE_DIR, "dados_empresa")
}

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

def convert_csv_to_json(csv_path, json_path, file_type):
    try:
        # Read the CSV file with latin1 encoding
        df = pd.read_csv(csv_path, sep=';', encoding='latin1')
        
        # Replace NaN and empty values with empty string
        df = df.fillna("")
        
        # For cad_cia_aberta, convert specific columns to strings and handle non-numeric values
        if file_type == "cad_cia_aberta":
            columns_to_remove = [
                'DENOM_SOCIAL', 'TP_ENDER', 'COMPL', 'BAIRRO', 'DDD_FAX', 'FAX',
                'DT_INI_RESP', 'LOGRADOURO_RESP', 'COMPL_RESP', 'BAIRRO_RESP',
                'MUN_RESP', 'UF_RESP', 'PAIS_RESP', 'CEP_RESP', 'DDD_FAX_RESP',
                'FAX_RESP', 'CNPJ_AUDITOR'
            ]
            df = df.drop(columns=columns_to_remove, errors='ignore')
            
            string_columns = ['CD_CVM', 'CEP', 'DDD_TEL', 'TEL', 'DDD_TEL_RESP', 'TEL_RESP']
            for col in string_columns:
                if col in df.columns:
                    df[col] = df[col].astype(str).replace("nan", "")
        
        # Reorder columns to have CD_CVM first
        if 'CD_CVM' in df.columns:
            columns = ['CD_CVM'] + [col for col in df.columns if col != 'CD_CVM']
            df = df[columns]
        
        # Convert to JSON
        json_data = df.to_dict(orient='records')
        
        # Ensure the output directory exists
        os.makedirs(os.path.dirname(json_path), exist_ok=True)
        
        # Write to JSON file
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)
        
        logging.info(f"Converted {csv_path} to {json_path}")
        
    except FileNotFoundError:
        logging.error(f"CSV file {csv_path} not found")
    except UnicodeDecodeError:
        logging.error(f"Unable to decode {csv_path} with latin1 encoding")
    except Exception as e:
        logging.error(f"Error converting {csv_path} to JSON: {str(e)}")

def extract_zip_content(content, base_name, year):
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zip_ref:
            # Log all files in the ZIP
            zip_files = zip_ref.namelist()
            logging.info(f"Files in {base_name}.zip: {zip_files}")
            
            for file_name in zip_files:
                if file_name.endswith(".csv") and any(tag in file_name for tag in ["BPA_con", "BPP_con", "DRE_con", "DFC_MD_con", "DVA_con"]):
                    # Determine file type
                    if "BPA_con" in file_name:
                        file_type = "BPA"
                    elif "BPP_con" in file_name:
                        file_type = "BPP"
                    elif "DRE_con" in file_name:
                        file_type = "DRE"
                    elif "DFC_MD_con" in file_name:
                        file_type = "DFC"
                    elif "DVA_con" in file_name:
                        file_type = "DVA"
                    else:
                        continue  # Skip if type not recognized

                    # Extract CSV file
                    output_csv_path = os.path.join(DATA_DIR, file_name.split('/')[-1])
                    with zip_ref.open(file_name) as zip_file, open(output_csv_path, 'wb') as f:
                        f.write(zip_file.read())
                    logging.info(f"Extracted {file_name} to {output_csv_path}")

                    # Convert to JSON and save
                    json_file_name = file_name.split('/')[-1].replace(".csv", ".json")
                    json_output_path = os.path.join(JSON_DIRS[file_type], json_file_name)
                    convert_csv_to_json(output_csv_path, json_output_path, file_type)

    
    except zipfile.BadZipFile:
        logging.error(f"Error: {base_name} is not a valid ZIP file")

def download_and_extract_file(file):
    url = file["url"]
    year = url.split('_')[-1].replace('.zip', '') if file["is_zip"] else None
    content = stream_file(url)
    if content:
        base_name = url.split("/")[-1].replace(".zip", "").replace(".csv", "")
        if file["is_zip"]:
            extract_zip_content(content, base_name, year)
        else:
            # For cad_cia_aberta.csv
            output_csv_path = os.path.join(DATA_DIR, base_name + ".csv")
            with open(output_csv_path, 'wb') as f:
                f.write(content)
            logging.info(f"Saved {base_name}.csv to {output_csv_path}")
            
            # Convert to JSON and save to dados_empresa
            json_output_path = os.path.join(JSON_DIRS["cad_cia_aberta"], "cad_cia_aberta.json")
            convert_csv_to_json(output_csv_path, json_output_path, "cad_cia_aberta")

def download_all_files():
    # Ensure JSON directories exist
    for dir_path in JSON_DIRS.values():
        os.makedirs(dir_path, exist_ok=True)
    
    files_to_process = generate_file_list()
    for i, file in enumerate(tqdm(files_to_process, desc="Processing files")):
        logging.info(f"Processing file {i + 1}/{len(files_to_process)}: {file['url']}")
        download_and_extract_file(file)

if __name__ == "__main__":
    download_all_files()