from datetime import date

from packages.providers.base import AsyncProvider


class BCBProvider(AsyncProvider):
    async def fetch_cdi(self, start: date, end: date) -> list[dict]:
        # SGS 12 provides CDI-over annualized percentage on business days.
        url = 'https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados'
        payload = await self.get_json(
            url,
            params={
                'formato': 'json',
                'dataInicial': start.strftime('%d/%m/%Y'),
                'dataFinal': end.strftime('%d/%m/%Y'),
            },
        )
        rows: list[dict] = []
        for item in payload or []:
            try:
                d, m, y = str(item.get('data')).split('/')
                value = float(str(item.get('valor')).replace(',', '.'))
                rows.append({'date': f'{y}-{m}-{d}', 'annual_rate_percent': value})
            except Exception:
                continue
        return rows
