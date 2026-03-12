import requests
from bs4 import BeautifulSoup
import os
import time

# Pasta onde os logos serão salvos
os.makedirs("logos_empresas", exist_ok=True)

# Número de páginas
NUM_PAGES = 8
BASE_URL = "https://investidor10.com.br/acoes/?pagina="

headers = {
    "User-Agent": "Mozilla/5.0"
}

for page in range(1, NUM_PAGES + 1):
    print(f"🔎 Processando página {page}...")
    url = f"{BASE_URL}{page}"
    response = requests.get(url, headers=headers)
    soup = BeautifulSoup(response.text, "html.parser")

    # Cada card de empresa
    empresas = soup.select(".companies-item")

    for empresa in empresas:
        # Nome da empresa
        nome_tag = empresa.select_one(".info .title")
        if not nome_tag:
            continue
        nome = nome_tag.text.strip().replace("/", "_").replace("\\", "_")

        # Logo da empresa
        img_tag = empresa.select_one("img")
        if not img_tag:
            continue

        # Verifica se usa data-src (lazy loading)
        logo_url = img_tag.get("data-src") or img_tag.get("src")
        if not logo_url:
            continue

        # Nome do arquivo
        ext = logo_url.split(".")[-1].split("?")[0]
        filename = f"logos_empresas/{nome}.{ext}"

        # Baixar imagem
        try:
            img_data = requests.get(logo_url, headers=headers).content
            with open(filename, "wb") as f:
                f.write(img_data)
            print(f"✅ Baixado: {filename}")
        except Exception as e:
            print(f"❌ Erro ao baixar {nome}: {e}")
        
    time.sleep(1)

print("🎉 Todos os logos foram baixados com sucesso.")
