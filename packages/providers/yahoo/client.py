import asyncio
import contextlib
import io
import logging
from datetime import date
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from packages.providers.base import AsyncProvider


class YahooProvider(AsyncProvider):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        logging.getLogger('yfinance').setLevel(logging.CRITICAL)

    @staticmethod
    def _latest_trading_date_sync() -> date | None:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            data = yf.download('^BVSP', period='5d', progress=False, auto_adjust=False)
        if data is None or data.empty:
            return None
        if isinstance(data.index[-1], datetime):
            return data.index[-1].date()
        return None

    async def latest_trading_date(self) -> date:
        latest = await asyncio.to_thread(self._latest_trading_date_sync)
        return latest or date.today()

    @staticmethod
    def _fetch_prices_yfinance_sync(symbol: str, start: date, end: date) -> list[dict]:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            data = yf.download(symbol, start=start.isoformat(), end=end.isoformat(), interval='1d', progress=False, auto_adjust=False)
        if data is None or data.empty:
            return []
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = [col[0] for col in data.columns]
        rows = []
        for ts, row in data.iterrows():
            try:
                rows.append(
                    {
                        'ts': ts.to_pydatetime().replace(tzinfo=timezone.utc),
                        'open': float(row['Open']) if row['Open'] is not None else None,
                        'high': float(row['High']) if row['High'] is not None else None,
                        'low': float(row['Low']) if row['Low'] is not None else None,
                        'close': float(row['Close']) if row['Close'] is not None else None,
                        'volume': float(row['Volume']) if row['Volume'] is not None else 0.0,
                    }
                )
            except Exception:
                continue
        return [r for r in rows if r['close'] is not None]

    async def fetch_prices(self, symbol: str, start: date, end: date) -> list[dict]:
        period1 = int(datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc).timestamp())
        period2 = int(datetime.combine(end, datetime.min.time(), tzinfo=timezone.utc).timestamp())
        url = f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}'
        try:
            payload = await self.get_json(
                url,
                params={
                    'period1': period1,
                    'period2': period2,
                    'interval': '1d',
                    'events': 'history',
                },
            )
        except Exception:
            return []
        result = payload.get('chart', {}).get('result') or []
        if not result:
            return []
        item = result[0]
        timestamps = item.get('timestamp') or []
        quote = (item.get('indicators', {}).get('quote') or [{}])[0]
        opens = quote.get('open') or []
        highs = quote.get('high') or []
        lows = quote.get('low') or []
        closes = quote.get('close') or []
        volumes = quote.get('volume') or []

        rows = []
        for i, ts in enumerate(timestamps):
            try:
                rows.append(
                    {
                        'ts': datetime.fromtimestamp(int(ts), tz=timezone.utc),
                        'open': float(opens[i]) if opens[i] is not None else None,
                        'high': float(highs[i]) if highs[i] is not None else None,
                        'low': float(lows[i]) if lows[i] is not None else None,
                        'close': float(closes[i]) if closes[i] is not None else None,
                        'volume': float(volumes[i]) if volumes[i] is not None else 0.0,
                    }
                )
            except Exception:
                continue
        return [r for r in rows if r['close'] is not None]

    @staticmethod
    def _fetch_company_overview_sync(symbol: str) -> dict:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            t = yf.Ticker(symbol)
            info = t.info or {}
            fast = getattr(t, 'fast_info', {}) or {}
            officers = info.get('companyOfficers') or []
            officers_clean = [
                {
                    'name': o.get('name'),
                    'title': o.get('title'),
                    'age': o.get('age'),
                    'total_pay': o.get('totalPay'),
                    'fiscal_year': o.get('fiscalYear'),
                }
                for o in officers
                if isinstance(o, dict)
            ]
        return {
            'symbol': symbol,
            'short_name': info.get('shortName'),
            'long_name': info.get('longName'),
            'sector': info.get('sector'),
            'industry': info.get('industry'),
            'website': info.get('website'),
            'long_business_summary': info.get('longBusinessSummary'),
            'market_cap': info.get('marketCap') or fast.get('market_cap'),
            'enterprise_value': info.get('enterpriseValue'),
            'trailing_pe': info.get('trailingPE'),
            'forward_pe': info.get('forwardPE'),
            'price_to_book': info.get('priceToBook'),
            'dividend_yield': info.get('dividendYield'),
            'beta': info.get('beta'),
            'currency': info.get('currency') or fast.get('currency'),
            'exchange': info.get('exchange'),
            'last_price': info.get('currentPrice') or fast.get('lastPrice'),
            'fifty_two_week_low': info.get('fiftyTwoWeekLow') or fast.get('yearLow'),
            'fifty_two_week_high': info.get('fiftyTwoWeekHigh') or fast.get('yearHigh'),
            'employees': info.get('fullTimeEmployees'),
            'country': info.get('country'),
            'city': info.get('city'),
            'state': info.get('state'),
            'address1': info.get('address1'),
            'phone': info.get('phone'),
            'fax': info.get('fax'),
            'held_percent_insiders': info.get('heldPercentInsiders'),
            'held_percent_institutions': info.get('heldPercentInstitutions'),
            'shares_outstanding': info.get('sharesOutstanding') or fast.get('shares'),
            'float_shares': info.get('floatShares'),
            'payout_ratio': info.get('payoutRatio'),
            'trailing_annual_dividend_rate': info.get('trailingAnnualDividendRate'),
            'trailing_annual_dividend_yield': info.get('trailingAnnualDividendYield'),
            'five_year_avg_dividend_yield': info.get('fiveYearAvgDividendYield'),
            'company_officers': officers_clean,
        }

    async def fetch_company_overview(self, symbol: str) -> dict:
        try:
            return await asyncio.to_thread(self._fetch_company_overview_sync, symbol)
        except Exception:
            return {'symbol': symbol}

    @staticmethod
    def _fetch_dividends_sync(symbol: str, lookback_years: int = 10) -> dict:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            t = yf.Ticker(symbol)
            div = t.dividends
        if div is None or len(div) == 0:
            return {'symbol': symbol, 'events': [], 'annual_totals': {}}
        now_year = datetime.now(timezone.utc).year
        start_year = now_year - max(lookback_years - 1, 0)
        events = []
        annual_totals: dict[str, float] = {}
        for ts, value in div.items():
            try:
                year = int(ts.year)
                if year < start_year:
                    continue
                date_str = ts.to_pydatetime().date().isoformat()
                amount = float(value)
                events.append({'date': date_str, 'amount': amount})
                key = str(year)
                annual_totals[key] = annual_totals.get(key, 0.0) + amount
            except Exception:
                continue
        events.sort(key=lambda x: x['date'])
        return {'symbol': symbol, 'events': events[-120:], 'annual_totals': annual_totals}

    async def fetch_dividends(self, symbol: str, lookback_years: int = 10) -> dict:
        try:
            return await asyncio.to_thread(self._fetch_dividends_sync, symbol, lookback_years)
        except Exception:
            return {'symbol': symbol, 'events': [], 'annual_totals': {}}
