import { useState, useEffect } from 'react';
import axios from 'axios';
import '../FundamentalAnalysis.css';

function FundamentalAnalysis() {
  const [companies, setCompanies] = useState([]);
  const [selectedCompany, setSelectedCompany] = useState('');
  const [selectedTicker, setSelectedTicker] = useState('');
  const [companyInfo, setCompanyInfo] = useState(null);
  const [indicators, setIndicators] = useState(null);
  const [financials, setFinancials] = useState({ BPA: [], BPP: [], DRE: [] });
  const [stockPrice, setStockPrice] = useState(null);
  const [betaMetrics, setBetaMetrics] = useState(null);
  const [valuation, setValuation] = useState(null);
  const [year, setYear] = useState(2024);
  const [searchTerm, setSearchTerm] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setLoading(true);
    axios.get('/api/companies')
      .then(response => {
        console.log('Raw API response:', response);
        console.log('Companies fetched:', response.data);
        const validCompanies = Array.isArray(response.data) ? 
          response.data.filter(company => typeof company === 'string' && company.trim()) : [];
        console.log('Valid companies after filtering:', validCompanies.slice(0, 10), '...');
        if (validCompanies.length === 0) {
          console.warn('No valid companies found in API response');
          setError('Nenhuma empresa válida encontrada na resposta da API.');
        }
        setCompanies(validCompanies);
        setLoading(false);
      })
      .catch(err => {
        console.error('Error fetching companies:', err);
        console.error('Error details:', err.response?.data || err.message);
        setError('Erro ao carregar lista de empresas: ' + (err.response?.data?.detail || err.message));
        setLoading(false);
      });
  }, []);

  const normalizeCompanyName = (name) => {
    if (!name) return '';
    let normalized = name.trim().toUpperCase();
    console.log(`Normalized company name: ${name} -> ${normalized}`);
    return normalized;
  };

  const extractIssuingCompany = (searchTerm) => {
    const tickerPattern = /^([A-Z]{4})(\d{1,2})(\.SA)?$/i;
    const match = searchTerm.match(tickerPattern);
    if (match) {
      return { issuingCompany: match[1], ticker: `${match[1]}${match[2]}.SA` };
    }
    return { issuingCompany: searchTerm, ticker: null };
  };

  const fetchCompanyData = async (companyName, ticker = null) => {
    if (!companyName) {
      console.log('No company name provided, skipping fetch.');
      return;
    }

    const normalizedName = normalizeCompanyName(companyName);
    setLoading(true);
    setError('');
    setStockPrice(null);
    setCompanyInfo(null);
    setIndicators(null);
    setFinancials({ BPA: [], BPP: [], DRE: [] });
    setBetaMetrics(null);
    setValuation(null);

    try {
      console.log(`Fetching company info for: ${normalizedName}`);
      const infoResponse = await axios.get(`/api/company_info/${encodeURIComponent(normalizedName)}`);
      console.log('Company Info Response:', infoResponse.data);
      setCompanyInfo(infoResponse.data);
      if (infoResponse.data.tickers && !ticker) {
        setSelectedTicker(infoResponse.data.tickers[0] || '');
      } else if (ticker) {
        setSelectedTicker(ticker);
      }

      console.log(`Fetching indicators for: ${normalizedName}, year: ${year}`);
      const indicatorsResponse = await axios.get(`/api/indicators/${encodeURIComponent(normalizedName)}/${year}`);
      console.log('Indicators:', indicatorsResponse.data);
      setIndicators(indicatorsResponse.data);

      console.log(`Fetching valuation for: ${normalizedName}, year: ${year}`);
      const valuationResponse = await axios.get(`/api/valuation/${encodeURIComponent(normalizedName)}/${year}`);
      console.log('Valuation:', valuationResponse.data);
      setValuation(valuationResponse.data);

      const financialsData = { BPA: [], BPP: [], DRE: [] };
      for (const type of ['BPA', 'BPP', 'DRE']) {
        console.log(`Fetching ${type} financials for: ${normalizedName}, year: ${year}`);
        const financialsResponse = await axios.get(`/api/financials/${type}/${encodeURIComponent(normalizedName)}/${year}`);
        console.log(`${type} Financials Response:`, financialsResponse.data);
        financialsData[type] = Array.isArray(financialsResponse.data) ? financialsResponse.data : [];
      }
      setFinancials(financialsData);

      console.log(`Fetching stock price for: ${normalizedName}, ticker: ${ticker || selectedTicker}`);
      const priceResponse = await axios.get(`/api/stock_price/${encodeURIComponent(normalizedName)}${ticker ? `?ticker=${encodeURIComponent(ticker)}` : selectedTicker ? `?ticker=${encodeURIComponent(selectedTicker)}` : ''}`);
      console.log('Stock Price Response:', priceResponse.data);
      setStockPrice(priceResponse.data || null);

      console.log(`Fetching beta for: ${normalizedName}, period: 1y, ticker: ${ticker || selectedTicker}`);
      const betaResponse = await axios.get(`/api/beta/${encodeURIComponent(normalizedName)}/1y${ticker ? `?ticker=${encodeURIComponent(ticker)}` : selectedTicker ? `?ticker=${encodeURIComponent(selectedTicker)}` : ''}`);
      console.log('Beta Metrics Response:', betaResponse.data);
      setBetaMetrics(betaResponse.data || null);

      setLoading(false);
    } catch (err) {
      console.error('Error fetching company data:', err.response?.data || err.message);
      setError(`Erro ao carregar dados da empresa: ${err.response?.data?.detail || err.message}`);
      setLoading(false);
    }
  };

  useEffect(() => {
    console.log(`Selected company changed to: ${selectedCompany}, year: ${year}, ticker: ${selectedTicker}`);
    if (selectedCompany) {
      const { issuingCompany, ticker } = extractIssuingCompany(selectedCompany);
      fetchCompanyData(issuingCompany, ticker);
    }
  }, [selectedCompany, year, selectedTicker]);

  const filteredCompanies = companies.reduce((acc, company) => {
    const normalizedSearch = searchTerm.toLowerCase();
    const matchesCompany = company.toLowerCase().includes(normalizedSearch);
    const tickerMatches = ['3', '4'].filter(suffix => 
      `${company}${suffix}`.toLowerCase().includes(normalizedSearch) ||
      `${company}${suffix}.sa`.toLowerCase().includes(normalizedSearch)
    );
    if (matchesCompany) acc.push({ type: 'company', value: company });
    tickerMatches.forEach(suffix => acc.push({ type: 'ticker', value: `${company}${suffix}` }));
    return acc;
  }, []);

  const handleSearchSubmit = () => {
    if (searchTerm) {
      console.log(`Submitting search: ${searchTerm}`);
      setSelectedCompany(searchTerm);
      setSearchTerm('');
      setSelectedTicker('');
    }
  };

  const calculateOpportunity = (valuationValue, stockPrice) => {
    if (!valuationValue || !stockPrice || valuationValue === Infinity || stockPrice.current_price === 0) {
      return { percentage: null, type: null };
    }
    const percentage = ((valuationValue - stockPrice.current_price) / stockPrice.current_price) * 100;
    const type = valuationValue > stockPrice.current_price ? 'Upside' : 'Downside';
    return { percentage: percentage.toFixed(2), type };
  };

  const grahamValuation = valuation ? valuation.find(v => v.method === 'Graham Valuation') : null;
  const dcfValuation = valuation ? valuation.find(v => v.method === 'DCF Valuation') : null;
  const grahamOpportunity = grahamValuation && stockPrice ? calculateOpportunity(grahamValuation.value, stockPrice) : null;
  const dcfOpportunity = dcfValuation && stockPrice ? calculateOpportunity(dcfValuation.value, stockPrice) : null;

  return (
    <div className="fundamental-analysis">
      <div className="fundamental-analysis-container">
        <h1>Análise Fundamentalista</h1>
        <div className="search-row">
          <div className="search-container">
            <input
              type="text"
              placeholder="Buscar empresa ou ticker (ex: ITUB, ITUB3, GGBR4)"
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
              onKeyPress={e => e.key === 'Enter' && handleSearchSubmit()}
            />
            {searchTerm && (
              <ul className="autocomplete-list">
                {filteredCompanies.length > 0 ? (
                  filteredCompanies.map(({ type, value }) => (
                    <li
                      key={value}
                      onClick={() => {
                        console.log(`Selected ${type}: ${value}`);
                        setSelectedCompany(value);
                        setSearchTerm('');
                        setSelectedTicker(type === 'ticker' ? `${value}.SA` : '');
                      }}
                    >
                      {value} ({type === 'company' ? 'Código' : 'Ticker'})
                    </li>
                  ))
                ) : (
                  <li className="empty">Nenhuma empresa ou ticker encontrado</li>
                )}
              </ul>
            )}
          </div>
          <select
            value={year}
            onChange={e => {
              console.log(`Year changed to: ${e.target.value}`);
              setYear(Number(e.target.value));
            }}
            className="year-select"
          >
            {Array.from({ length: 16 }, (_, i) => 2025 - i).map(y => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
          {companyInfo?.tickers && companyInfo.tickers.length > 0 && (
            <select
              value={selectedTicker}
              onChange={e => {
                console.log(`Selected ticker: ${e.target.value}`);
                setSelectedTicker(e.target.value);
              }}
              className="ticker-select"
            >
              <option value="">Selecionar Ticker</option>
              {companyInfo.tickers.map(ticker => (
                <option key={ticker} value={ticker}>{ticker}</option>
              ))}
            </select>
          )}
        </div>
        {loading && (
          <div className="loading">
            <div className="loader"></div>
            <p>Carregando...</p>
          </div>
        )}
        {error && (
          <p className="error">{error}</p>
        )}
        {selectedCompany && (
          <div className="space-y-12">
            {companyInfo && (
              <div className="company-info">
                <h2>{companyInfo.DENOM_COMERC}</h2>
                <div className="company-info-grid">
                  <p><span>CNPJ:</span> {companyInfo.CNPJ_CIA}</p>
                  <p><span>Código CVM:</span> {companyInfo.CD_CVM}</p>
                  <p><span>Situação:</span> {companyInfo.SIT}</p>
                  <p><span>Data de Constituição:</span> {companyInfo.DT_CONST}</p>
                  <p><span>Setor:</span> {companyInfo.SETOR_ATIV}</p>
                  <p><span>Tipo de Mercado:</span> {companyInfo.TP_MERC}</p>
                  <p><span>Tickers Disponíveis:</span> {companyInfo.tickers && companyInfo.tickers.length > 0 ? companyInfo.tickers.join(', ') : 'N/A'}</p>
                  {stockPrice ? (
                    <p>
                      <span>Preço Atual ({stockPrice.ticker}):</span>{' '}
                      {stockPrice.current_price.toLocaleString('pt-BR', {
                        style: 'currency',
                        currency: stockPrice.currency,
                      })}
                    </p>
                  ) : (
                    <p><span>Preço Atual:</span> Indisponível</p>
                  )}
                  {betaMetrics ? (
                    <p>
                      <span>Beta (1 ano):</span> {betaMetrics.Beta}
                    </p>
                  ) : (
                    <p><span>Beta (1 ano):</span> Indisponível</p>
                  )}
                </div>
              </div>
            )}
            {indicators && (
              <div className="indicators">
                <h2>Indicadores ({year})</h2>
                <div className="indicators-grid">
                  {['Endividamento', 'Rentabilidade', 'Eficiência', 'Valuation'].map(category => (
                    <div key={category} className="indicator-card">
                      <h3>{category}</h3>
                      <ul>
                        {indicators[category].map(ind => (
                          <li key={ind.name}>
                            <span>{ind.name}</span>
                            <span>{ind.value === null || ind.value === Infinity ? 'N/A' : `${ind.value.toLocaleString('pt-BR')} ${ind.unit}`}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {valuation && (
              <div className="valuation">
                <h2>Valuation ({year})</h2>
                <div className="indicators-grid">
                  <div className="indicator-card">
                    <h3>Graham Valuation</h3>
                    <ul>
                      {grahamValuation && (
                        <li>
                          <span>Valor Intrínseco (Graham)</span>
                          <span>
                            {grahamValuation.value === null || grahamValuation.value === Infinity
                              ? 'N/A'
                              : grahamValuation.value.toLocaleString('pt-BR', {
                                  style: 'currency',
                                  currency: 'BRL',
                                })}
                          </span>
                        </li>
                      )}
                      {stockPrice && (
                        <li>
                          <span>Preço Atual ({stockPrice.ticker})</span>
                          <span>
                            {stockPrice.current_price.toLocaleString('pt-BR', {
                              style: 'currency',
                              currency: stockPrice.currency,
                            })}
                          </span>
                        </li>
                      )}
                      {grahamOpportunity && grahamOpportunity.percentage && (
                        <li className={grahamOpportunity.type === 'Upside' ? 'text-green-600' : 'text-red-600'}>
                          <span>Potencial ({grahamOpportunity.type})</span>
                          <span>{grahamOpportunity.percentage}%</span>
                        </li>
                      )}
                    </ul>
                  </div>
                  <div className="indicator-card">
                    <h3>DCF Valuation</h3>
                    <ul>
                      {dcfValuation && (
                        <li>
                          <span>Valor Intrínseco (DCF)</span>
                          <span>
                            {dcfValuation.value === null || dcfValuation.value === Infinity
                              ? 'N/A'
                              : dcfValuation.value.toLocaleString('pt-BR', {
                                  style: 'currency',
                                  currency: 'BRL',
                                })}
                          </span>
                        </li>
                      )}
                      {stockPrice && (
                        <li>
                          <span>Preço Atual ({stockPrice.ticker})</span>
                          <span>
                            {stockPrice.current_price.toLocaleString('pt-BR', {
                              style: 'currency',
                              currency: stockPrice.currency,
                            })}
                          </span>
                        </li>
                      )}
                      {dcfOpportunity && dcfOpportunity.percentage && (
                        <li className={dcfOpportunity.type === 'Upside' ? 'text-green-600' : 'text-red-600'}>
                          <span>Potencial ({dcfOpportunity.type})</span>
                          <span>{dcfOpportunity.percentage}%</span>
                        </li>
                      )}
                    </ul>
                  </div>
                </div>
              </div>
            )}
            <div className="financials">
              <h2>Balanços ({year})</h2>
              {['BPA', 'BPP', 'DRE'].map(type => (
                <div key={type} className="financial-section">
                  <h3>{type}</h3>
                  {financials[type].length > 0 ? (
                    <div className="financial-table-container">
                      <table className="financial-table">
                        <thead>
                          <tr>
                            <th>Código</th>
                            <th>Descrição</th>
                            <th>Valor (R$ mil)</th>
                          </tr>
                        </thead>
                        <tbody>
                          {financials[type].map((item, index) => (
                            <tr key={`${item.CD_CONTA}-${index}`}>
                              <td>{item.CD_CONTA}</td>
                              <td>{item.DS_CONTA}</td>
                              <td>{item.VL_CONTA.toLocaleString('pt-BR')}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p className="no-data">Nenhum dado disponível para {type}.</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default FundamentalAnalysis;