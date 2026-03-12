import requests
import zipfile
import os
import csv
import json
from io import BytesIO
from datetime import datetime

# Base URL for FRE data
BASE_URL = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/"

# Destination directory
DEST_DIR = r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\backend\data\FRE"

# Log file for errors
LOG_FILE = os.path.join(DEST_DIR, "fre_processing_errors.log")

# Ensure destination directory exists
os.makedirs(DEST_DIR, exist_ok=True)

def log_error(message):
    """Log errors to a file and print to console."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(f"[{timestamp}] {message}\n")
    print(f"[{timestamp}] {message}")

def download_and_extract_zip(year):
    """Download and extract ZIP file for a given year."""
    zip_url = f"{BASE_URL}fre_cia_aberta_{year}.zip"
    year_dir = os.path.join(DEST_DIR, str(year))
    os.makedirs(year_dir, exist_ok=True)
    
    try:
        response = requests.get(zip_url, stream=True)
        response.raise_for_status()
        
        temp_dir = os.path.join(year_dir, f"temp_{year}")
        os.makedirs(temp_dir, exist_ok=True)
        
        with zipfile.ZipFile(BytesIO(response.content)) as z:
            z.extractall(temp_dir)
        return temp_dir
    except requests.RequestException as e:
        log_error(f"Failed to download data for {year}: {e}")
        return None
    except zipfile.BadZipFile:
        log_error(f"Invalid ZIP file for {year}")
        return None

def save_json(data, filename, year):
    """Save data to a JSON file in year-specific directory."""
    year_dir = os.path.join(DEST_DIR, str(year))
    output_file = os.path.join(year_dir, f"{filename.replace('.csv', '')}.json")
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"Saved JSON file: {output_file}")
    except Exception as e:
        log_error(f"Error saving JSON for {filename} (year {year}): {e}")

def process_csv_to_json(temp_dir, year):
    """Process CSV files in temp directory and save each as a separate JSON file."""
    processed_files = 0
    
    # List of expected CSV files with year suffix
    expected_files = {
        f"fre_cia_aberta_{year}.csv",
        f"fre_cia_aberta_responsavel_{year}.csv",
        f"fre_cia_aberta_auditor_{year}.csv",
        f"fre_cia_aberta_auditor_responsavel_{year}.csv",
        f"fre_cia_aberta_informacao_financeira_{year}.csv",
        f"fre_cia_aberta_distribuicao_dividendos_{year}.csv",
        f"fre_cia_aberta_distribuicao_dividendos_classe_acao_{year}.csv",
        f"fre_cia_aberta_endividamento_{year}.csv",
        f"fre_cia_aberta_obrigacao_{year}.csv",
        f"fre_cia_aberta_historico_emissor_{year}.csv",
        f"fre_cia_aberta_ativo_imobilizado_{year}.csv",
        f"fre_cia_aberta_ativo_intangivel_{year}.csv",
        f"fre_cia_aberta_participacao_sociedade_{year}.csv",
        f"fre_cia_aberta_participacao_sociedade_valorizacao_acao_{year}.csv",
        f"fre_cia_aberta_administrador_membro_conselho_fiscal_{year}.csv",
        f"fre_cia_aberta_membro_comite_{year}.csv",
        f"fre_cia_aberta_relacao_familiar_{year}.csv",
        f"fre_cia_aberta_relacao_subordinacao_{year}.csv",
        f"fre_cia_aberta_remuneracao_total_orgao_{year}.csv",
        f"fre_cia_aberta_remuneracao_maxima_minima_media_{year}.csv",
        f"fre_cia_aberta_posicao_acionaria_{year}.csv",
        f"fre_cia_aberta_posicao_acionaria_classe_acao_{year}.csv",
        f"fre_cia_aberta_distribuicao_capital_{year}.csv",
        f"fre_cia_aberta_distribuicao_capital_classe_acao_{year}.csv",
        f"fre_cia_aberta_transacao_parte_relacionada_{year}.csv",
        f"fre_cia_aberta_capital_social_{year}.csv",
        f"fre_cia_aberta_capital_social_classe_acao_{year}.csv",
        f"fre_cia_aberta_capital_social_titulo_conversivel_{year}.csv",
        f"fre_cia_aberta_capital_social_aumento_{year}.csv",
        f"fre_cia_aberta_capital_social_aumento_classe_acao_{year}.csv",
        f"fre_cia_aberta_capital_social_desdobramento_{year}.csv",
        f"fre_cia_aberta_capital_social_desdobramento_classe_acao_{year}.csv",
        f"fre_cia_aberta_capital_social_reducao_{year}.csv",
        f"fre_cia_aberta_capital_social_reducao_classe_acao_{year}.csv",
        f"fre_cia_aberta_direito_acao_{year}.csv",
        f"fre_cia_aberta_volume_valor_mobiliario_{year}.csv",
        f"fre_cia_aberta_outro_valor_mobiliario_{year}.csv",
        f"fre_cia_aberta_titular_valor_mobiliario_{year}.csv",
        f"fre_cia_aberta_mercado_estrangeiro_{year}.csv",
        f"fre_cia_aberta_titulo_exterior_{year}.csv",
        f"fre_cia_aberta_plano_recompra_{year}.csv",
        f"fre_cia_aberta_plano_recompra_classe_acao_{year}.csv",
        f"fre_cia_aberta_valor_mobiliario_tesouraria_movimentacao_{year}.csv",
        f"fre_cia_aberta_politica_negociacao_{year}.csv",
        f"fre_cia_aberta_politica_negociacao_cargo_{year}.csv",
        f"fre_cia_aberta_administrador_declaracao_genero_{year}.csv",
        f"fre_cia_aberta_administrador_declaracao_raca_{year}.csv",
        f"fre_cia_aberta_remuneracao_variavel_{year}.csv",
        f"fre_cia_aberta_remuneracao_acao_{year}.csv",
        f"fre_cia_aberta_acao_entregue_{year}.csv",
        f"fre_cia_aberta_empregado_posicao_declaracao_genero_{year}.csv",
        f"fre_cia_aberta_empregado_posicao_declaracao_raca_{year}.csv",
        f"fre_cia_aberta_empregado_posicao_faixa_etaria_{year}.csv",
        f"fre_cia_aberta_empregado_posicao_local_{year}.csv",
        f"fre_cia_aberta_empregado_local_declaracao_genero_{year}.csv",
        f"fre_cia_aberta_empregado_local_declaracao_raca_{year}.csv",
        f"fre_cia_aberta_empregado_local_faixa_etaria_{year}.csv"
    }
    
    # Track found files to identify missing ones
    found_files = set()
    
    for file in os.listdir(temp_dir):
        if file.endswith(".csv"):
            if file in expected_files:
                found_files.add(file)
                file_path = os.path.join(temp_dir, file)
                try:
                    # Initialize list for this file's records
                    records = []
                    
                    # Read CSV with robust error handling
                    with open(file_path, 'r', encoding='latin1', newline='') as f:
                        reader = csv.DictReader(f, delimiter=';')
                        fieldnames = reader.fieldnames
                        if not fieldnames:
                            log_error(f"No headers found in {file} (year {year})")
                            continue
                        for row_num, row in enumerate(reader, start=2):  # Start at 2 to account for header
                            try:
                                # Ensure row has expected number of fields
                                if len(row) == len(fieldnames):
                                    records.append(dict(row))
                                else:
                                    log_error(f"Skipping row {row_num} in {file} (year {year}): Expected {len(fieldnames)} fields, found {len(row)} - Row: {row}")
                            except Exception as e:
                                log_error(f"Error in {file} (year {year}), row {row_num}: {e} - Row: {row}")
                    
                    # Add metadata
                    for record in records:
                        record['Year'] = year
                        record['Source_File'] = file
                    
                    # Save to individual JSON file
                    if records:
                        save_json(records, file, year)
                        print(f"Successfully processed {file} with {len(records)} records for year {year}")
                    else:
                        log_error(f"No valid data processed from {file} (year {year})")
                except Exception as e:
                    log_error(f"Error processing {file} (year {year}): {e}")
            else:
                log_error(f"Unexpected CSV file found: {file} (year {year})")
    
    # Log missing expected files
    missing_files = expected_files - found_files
    for missing_file in missing_files:
        log_error(f"Expected CSV file not found: {missing_file} (year {year})")
    
    return len(found_files)

def cleanup_temp_dir(temp_dir):
    """Remove temporary directory and its contents."""
    try:
        for root, dirs, files in os.walk(temp_dir, topdown=False):
            for file in files:
                os.remove(os.path.join(root, file))
            for dir in dirs:
                os.rmdir(os.path.join(root, dir))
        os.rmdir(temp_dir)
    except Exception as e:
        log_error(f"Error cleaning up {temp_dir}: {e}")

def main():
    print("Processing data for years 2010 to 2024...")
    
    # Clear previous log file
    if os.path.exists(LOG_FILE):
        os.remove(LOG_FILE)
    
    total_processed = 0
    for year in range(2010, 2025):
        print(f"\nProcessing year {year}...")
        
        # Download and extract ZIP
        temp_dir = download_and_extract_zip(year)
        if not temp_dir:
            continue
        
        # Process CSV files and save as separate JSON files
        processed_count = process_csv_to_json(temp_dir, year)
        total_processed += processed_count
        
        if processed_count == 0:
            log_error(f"No CSV files processed for year {year}")
        else:
            print(f"Processed {processed_count} CSV files for year {year}")
        
        # Clean up temporary directory
        cleanup_temp_dir(temp_dir)
    
    print(f"\nCompleted processing. Total CSV files processed: {total_processed}")

if __name__ == "__main__":
    main()