import requests
import base64
import json
import time
from requests.exceptions import HTTPError

# Base URL for the API
base_url = "https://sistemaswebb3-listados.b3.com.br/listedCompaniesProxy/CompanyCall/GetInitialCompanies/"

# Total number of pages.
total_pages = 151
start_page = 0

# Load existing data if resuming
try:
    with open(r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\Clean_Data_Json\dados_empresa\ticker_b3.json", "r", encoding="utf-8") as f:
        existing_data = json.load(f)
        all_companies = existing_data.get("results", [])
        print(f"Loaded {len(all_companies)} existing companies from all_b3_companies.json")
except FileNotFoundError:
    all_companies = []
    print("No existing file found, starting fresh")

# Iterate through each page starting from start_page
for page in range(start_page, total_pages + 1):
    # Create the query parameter
    query = {
        "language": "pt-br",
        "pageNumber": page,
        "pageSize": 20
    }
    
    # Encode the query to base64
    query_str = json.dumps(query)
    encoded_query = base64.b64encode(query_str.encode()).decode()
    
    # Construct the full URL
    full_url = f"{base_url}{encoded_query}"
    
    # Retry logic for handling 429 errors
    for attempt in range(3):  # Try up to 3 times
        try:
            response = requests.get(full_url)
            response.raise_for_status()  # Check for HTTP errors
            data = response.json()
            
            # Extract the companies from the 'results' field
            companies = data.get("results", [])
            all_companies.extend(companies)
            
            print(f"Fetched page {page}/{total_pages} with {len(companies)} companies")
            
            # Save progress after each successful page
            output = {
                "page": {
                    "pageNumber": 1,
                    "pageSize": len(all_companies),
                    "totalRecords": len(all_companies),
                    "totalPages": 1
                },
                "results": all_companies
            }
            with open(r"C:\Users\gabri\OneDrive\Desktop\bamenrindus_invest\Clean_Data_Json\dados_empresa\ticker_b3.json", "w", encoding="utf-8") as f:
                json.dump(output, f, ensure_ascii=False, indent=2)
            
            # Increased delay to avoid rate limits
            time.sleep(0.6)  # Wait 2 seconds between requests
            break  # Exit retry loop on success
            
        except HTTPError as e:
            if response.status_code == 429:
                print(f"Rate limit hit on page {page}, attempt {attempt + 1}/3. Waiting 10 seconds...")
                time.sleep(10)  # Wait longer for rate limit reset
                continue
            else:
                print(f"Error fetching page {page}: {e}")
                break
        except requests.RequestException as e:
            print(f"Error fetching page {page}: {e}")
            break

print(f"Saved {len(all_companies)} companies to all_b3_companies.json")