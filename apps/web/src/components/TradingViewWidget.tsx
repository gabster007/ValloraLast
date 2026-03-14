import { useMemo } from 'react';

function toTradingViewSymbol(raw: string): string {
  const s = (raw || '').toUpperCase().replace('.SA', '');
  if (/\d$/.test(s)) return `BMFBOVESPA:${s}`;
  return `BMFBOVESPA:${s}3`;
}

export default function TradingViewWidget({ symbol }: { symbol: string }) {
  const tvSymbol = useMemo(() => toTradingViewSymbol(symbol), [symbol]);
  const src = useMemo(() => {
    const params = new URLSearchParams({
      symbol: tvSymbol,
      interval: 'D',
      hide_side_toolbar: '0',
      symboledit: '1',
      saveimage: '1',
      toolbarbg: '0f172a',
      studies: 'MACD@tv-basicstudies,RSI@tv-basicstudies,BB@tv-basicstudies',
      theme: 'dark',
      style: '1',
      timezone: 'Etc/UTC',
      withdateranges: '1',
      hideideas: '1'
    });
    return `https://s.tradingview.com/widgetembed/?frameElementId=tradingview_widget&${params.toString()}`;
  }, [tvSymbol]);

  return (
    <div className="h-[700px] w-full overflow-hidden rounded-lg border border-slate-800">
      <iframe title={`TradingView ${tvSymbol}`} src={src} className="h-full w-full" frameBorder="0" allowTransparency />
    </div>
  );
}
