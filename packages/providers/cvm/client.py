import re

from packages.providers.base import AsyncProvider


class CVMProvider(AsyncProvider):
    base_url = 'https://dados.cvm.gov.br/dados/CIA_ABERTA'

    async def fetch_company_registry_csv(self) -> bytes:
        # CAD file is published as CSV.
        url = f'{self.base_url}/CAD/DADOS/cad_cia_aberta.csv'
        return await self.get_bytes(url)

    async def fetch_dfp_year_zip(self, year: int) -> bytes:
        url = f'{self.base_url}/DOC/DFP/DADOS/dfp_cia_aberta_{year}.zip'
        return await self.get_bytes(url)

    async def fetch_itr_year_zip(self, year: int) -> bytes:
        url = f'{self.base_url}/DOC/ITR/DADOS/itr_cia_aberta_{year}.zip'
        return await self.get_bytes(url)

    async def fetch_fca_year_zip(self, year: int) -> bytes:
        url = f'{self.base_url}/DOC/FCA/DADOS/fca_cia_aberta_{year}.zip'
        return await self.get_bytes(url)

    async def fetch_fre_year_zip(self, year: int) -> bytes:
        url = f'{self.base_url}/DOC/FRE/DADOS/fre_cia_aberta_{year}.zip'
        return await self.get_bytes(url)

    async def list_available_dfp_years(self) -> list[int]:
        url = f'{self.base_url}/DOC/DFP/DADOS/'
        response = await self.client.get(url)
        response.raise_for_status()
        years = {int(match.group(1)) for match in re.finditer(r'dfp_cia_aberta_(\d{4})\.zip', response.text)}
        return sorted(years)

    async def list_available_itr_years(self) -> list[int]:
        url = f'{self.base_url}/DOC/ITR/DADOS/'
        response = await self.client.get(url)
        response.raise_for_status()
        years = {int(match.group(1)) for match in re.finditer(r'itr_cia_aberta_(\d{4})\.zip', response.text)}
        return sorted(years)

    async def list_available_fca_years(self) -> list[int]:
        url = f'{self.base_url}/DOC/FCA/DADOS/'
        response = await self.client.get(url)
        response.raise_for_status()
        years = {int(match.group(1)) for match in re.finditer(r'fca_cia_aberta_(\d{4})\.zip', response.text)}
        return sorted(years)

    async def list_available_fre_years(self) -> list[int]:
        url = f'{self.base_url}/DOC/FRE/DADOS/'
        response = await self.client.get(url)
        response.raise_for_status()
        years = {int(match.group(1)) for match in re.finditer(r'fre_cia_aberta_(\d{4})\.zip', response.text)}
        return sorted(years)
