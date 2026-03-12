import { useState, useEffect } from 'react';
import axios from 'axios';
import '../QuantitativeAnalysis.css';

function QuantitativeAnalysis() {
  const [companies, setCompanies] = useState([]);
  const [selectedCompany, setSelectedCompany] = useState('');
  const [period, setPeriod] = useState('1y');
  const [betaMetrics, setBetaMetrics] = useState(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const periodMap = {
    '1y': '1 year',
    '3y': '3 years',
    '5y': '5 years',
    '10y': '10 years',
  };

  // Fetch companies list from API
  useEffect(() => {
    const fetchCompanies = async () => {
      setLoading(true);
      try {
        // Replace with your actual API endpoint for fetching companies
        const response = await axios.get('/api/companies');
        setCompanies(response.data); // Expecting an array of company names
        setLoading(false);
      } catch (err) {
        console.error('Error fetching companies:', err.response?.data || err.message);
        setError(`Erro ao carregar lista de empresas: ${err.response?.data?.detail || err.message}`);
        setLoading(false);
      }
    };

    fetchCompanies();
  }, []);

  // Fetch beta metrics for the selected company and period
  const fetchBetaMetrics = async (companyName, period) => {
    if (!companyName || !period) return;

    setLoading(true);
    setError('');
    try {
      const response = await axios.get(`/api/beta/${encodeURIComponent(companyName)}/${period}`);
      console.log('Beta Metrics:', response.data);
      setBetaMetrics(response.data);
      setLoading(false);
    } catch (err) {
      console.error('Error fetching beta metrics:', err.response?.data || err.message);
      setError(`Erro ao carregar métricas de beta: ${err.response?.data?.detail || err.message}`);
      setLoading(false);
    }
  };

  useEffect(() => {
    if (selectedCompany) {
      fetchBetaMetrics(selectedCompany, period);
    }
  }, [selectedCompany, period]);

  const filteredCompanies = companies.filter((company) =>
    company.toLowerCase().includes(searchTerm.toLowerCase())
  );

  return (
    <div className="quantitative-analysis-page">
      <div className="inner-container">
        <h1>Quantitative Analysis</h1>
        <div className="search-row">
          <div className="search-container">
            <input
              type="text"
              placeholder="Buscar empresa (ex: VALE S.A.)"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
            {searchTerm && (
              <ul className="autocomplete-list">
                {filteredCompanies.length > 0 ? (
                  filteredCompanies.map((company) => (
                    <li
                      key={company}
                      onClick={() => {
                        setSelectedCompany(company);
                        setSearchTerm('');
                      }}
                    >
                      {company}
                    </li>
                  ))
                ) : (
                  <li className="empty">Nenhuma empresa encontrada</li>
                )}
              </ul>
            )}
          </div>
          <select
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            className="period-select"
          >
            {Object.entries(periodMap).map(([key, value]) => (
              <option key={key} value={key}>{value}</option>
            ))}
          </select>
        </div>
        {loading && (
          <div className="loading">
            <div className="loader"></div>
            <p>Carregando...</p>
          </div>
        )}
        {error && <p className="error">{error}</p>}
        {selectedCompany && betaMetrics && (
          <div className="metrics-card">
            <h2>
              {selectedCompany} - Beta Metrics ({periodMap[period]})
            </h2>
            <div className="metrics-grid">
              <p>
                <span>Beta:</span> {betaMetrics.Beta.toFixed(2)}
              </p>
              <p>
                <span>Correlation:</span> {betaMetrics.Correlation.toFixed(2)}
              </p>
              <p>
                <span>Vol. Diário (%):</span> {betaMetrics.Vol_Daily.toFixed(2)}
              </p>
              <p>
                <span>Vol. Anual (%):</span> {betaMetrics.Vol_Annual.toFixed(2)}
              </p>
              <p>
                <span>Última Atualização:</span> {betaMetrics.Last_Update}
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default QuantitativeAnalysis;