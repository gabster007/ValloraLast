import pandas as pd
import json
import os

def clean_csv_to_json(input_file, output_file):
    try:
        # Read the CSV file with latin1 encoding
        df = pd.read_csv(input_file, sep=';', encoding='latin1')
        
        # List of columns to remove
        columns_to_remove = [
            'DENOM_SOCIAL', 'TP_ENDER', 'COMPL', 'BAIRRO', 'DDD_FAX', 'FAX',
            'DT_INI_RESP', 'LOGRADOURO_RESP', 'COMPL_RESP', 'BAIRRO_RESP',
            'MUN_RESP', 'UF_RESP', 'PAIS_RESP', 'CEP_RESP', 'DDD_FAX_RESP',
            'FAX_RESP', 'CNPJ_AUDITOR'
        ]
        
        # Remove specified columns
        df_cleaned = df.drop(columns=columns_to_remove, errors='ignore')
        
        # Replace NaN and empty values with empty string
        df_cleaned = df_cleaned.fillna("")
        
        # Convert specific columns to strings
        string_columns = ['CD_CVM', 'CEP', 'DDD_TEL', 'TEL', 'DDD_TEL_RESP', 'TEL_RESP']
        for col in string_columns:
            if col in df_cleaned.columns:
                df_cleaned[col] = df_cleaned[col].astype(str).replace("nan", "")
        
        # Reorder columns to have CD_CVM first
        if 'CD_CVM' in df_cleaned.columns:
            columns = ['CD_CVM'] + [col for col in df_cleaned.columns if col != 'CD_CVM']
            df_cleaned = df_cleaned[columns]
        
        # Convert to JSON
        json_data = df_cleaned.to_dict(orient='records')
        
        # Write to output file
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)
        
        print(f"Successfully converted {input_file} to {output_file}")
        
    except FileNotFoundError:
        print(f"Error: Input file {input_file} not found")
    except UnicodeDecodeError:
        print(f"Error: Unable to decode file with latin1 encoding. Try checking the file's encoding.")
    except Exception as e:
        print(f"Error occurred: {str(e)}")

if __name__ == "__main__":
    input_file = r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\data\cad_cia_aberta.csv"
    output_file = r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\Clean_Data_Json\cad_cia_aberta_cleaned.json"
    
    # Ensure the output directory exists
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    
    clean_csv_to_json(input_file, output_file)