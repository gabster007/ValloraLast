import { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Chart as ChartJS, CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend } from 'chart.js';
import { Bar } from 'react-chartjs-2';
import axios from 'axios';
import ErrorBoundary from './ErrorBoundary';
import '../InvestorProfilePage.css';

// Register Chart.js components
ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

// Backend API endpoint
const API_URL = 'http://127.0.0.1:8000/api/investor-profile';

function InvestorProfileAnalysis() {
  const [answers, setAnswers] = useState(Array(15).fill(null));
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const navigate = useNavigate();

  const questions = [
    { text: 'Qual é sua faixa etária?', options: ['Mais de 60 anos', 'Entre 46 e 60 anos', 'Entre 30 e 45 anos', 'Menos de 30 anos'] },
    { text: 'Qual é sua renda mensal líquida?', options: ['Até R$5.000', 'De R$5.001 a R$15.000', 'De R$15.001 a R$30.000', 'Acima de R$30.000'] },
    { text: 'Por quanto tempo você pode manter o dinheiro investido sem precisar dele?', options: ['Menos de 1 ano', 'De 1 a 3 anos', 'De 3 a 5 anos', 'Mais de 5 anos'] },
    { text: 'Qual é seu grau de conhecimento sobre investimentos?', options: ['Nenhum', 'Básico', 'Intermediário', 'Avançado'] },
    { text: 'Você já investiu em produtos de renda variável (ações, FIIs, cripto)?', options: ['Nunca', 'Raramente', 'Frequentemente', 'Sempre'] },
    { text: 'Se seus investimentos caírem 20% em 3 meses, você...', options: ['Venderia tudo imediatamente', 'Esperaria se recuperar', 'Aproveitaria para comprar mais', 'Investiria mais ainda'] },
    { text: 'Qual destas frases mais representa sua atitude?', options: ['Odeio perder dinheiro', 'Prefiro retorno estável mesmo que menor', 'Aceito riscos calculados por melhores retornos', 'Quero o maior retorno, mesmo com risco elevado'] },
    { text: 'Escolha a carteira hipotética preferida:', options: ['95% chance de ganhar 5%, 5% de perder 2%', '85% de ganhar 8%, 15% de perder 5%', '70% de ganhar 15%, 30% de perder 10%', '50% de ganhar 30%, 50% de perder 20%'] },
    { text: 'Sua renda mensal é estável?', options: ['Muito instável', 'Razoavelmente instável', 'Estável', 'Muito estável'] },
    { text: 'Você possui uma reserva de emergência (6 meses de despesas)?', options: ['Não possuo', 'Menos de 3 meses', 'De 3 a 6 meses', 'Sim, mais de 6 meses'] },
    { text: 'Você precisa do retorno para atingir um objetivo essencial (ex: aposentadoria, faculdade)?', options: ['Sim, objetivo essencial', 'Importante, mas posso ajustar', 'Metas flexíveis', 'Sem metas específicas'] },
    { text: 'Qual retorno anual você espera obter?', options: ['Até 6% ao ano', 'Entre 7% e 9%', 'Entre 10% e 12%', 'Mais de 13%'] },
    { text: 'Você aceitaria investir em setores de maior risco (como cripto ou tecnologia)?', options: ['Não', 'Sim, com parte pequena', 'Sim, se o retorno justificar', 'Sim, gosto de inovação'] },
    { text: 'Você se preocupa com sustentabilidade ou ética dos investimentos?', options: ['Sim, é essencial', 'Sim, se possível', 'Não é um critério', 'Quero lucro acima de tudo'] },
    { text: 'Com que frequência deseja acompanhar seus investimentos?', options: ['Prefiro deixar com especialistas', 'Uma vez por mês', 'Semanalmente', 'Diariamente'] },
    { text: 'Você tem duas opções de investimento para um horizonte de 10 anos:', options: ['Opção A: Investir em um fundo mútuo que replica todo o mercado de ações. Há 50% de chance de obter 12% de retorno ao ano, e 50% de chance de obter 0% de retorno. Ao final do período, você recebe ao menos o valor investido de volta, sem perdas no principal.', 'Opção B: Investir em um título público do Tesouro Nacional que oferece 6% de retorno ao ano garantido, desde que você mantenha o investimento até o vencimento.'] },
  ];

  const calculateProfile = async () => {
    setIsLoading(true);
    setError(null);
    try {
      console.log('Sending answers:', answers.join(','));
      const response = await axios.post(API_URL, new URLSearchParams({ answers: answers.join(',') }), {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      });
      console.log('Response received:', response.data);
      if (response.data.error) {
        setError(response.data.error);
      } else {
        setProfile(response.data.profile);
      }
    } catch (err) {
      console.error('API error:', err.response ? err.response.data : err.message);
      setError('Failed to fetch profile. Please try again or check your internet connection.');
    } finally {
      setIsLoading(false);
    }
  };

  const data = profile
    ? {
        labels: ['Risco', 'Retorno Esperado'],
        datasets: [
          {
            label: 'Perfil de Investidor',
            data: [
              parseInt(profile.risk.replace('Baixo', '30').replace('Médio', '50').replace('Alto', '70').replace('Muito Alto', '90')),
              parseFloat(profile.expectedReturn),
            ],
            backgroundColor: ['#14213D', '#c77c03'],
            borderWidth: 1,
          },
        ],
      }
    : { labels: [], datasets: [] };

  const options = {
    responsive: true,
    plugins: {
      legend: { position: 'top' },
      title: { display: true, text: 'Análise de Risco vs. Retorno' },
    },
    scales: {
      y: { beginAtZero: true, max: 100, title: { display: true, text: 'Percentual (%)' } },
    },
  };

  return (
    <ErrorBoundary>
      <div className="investor-profile-page">
        <header className="profile-header">
          <h1 className="profile-title">Defina Seu Perfil de Investidor</h1>
          <nav className="profile-nav">
            <Link to="/dashboard" className="nav-link">Voltar ao Dashboard</Link>
          </nav>
        </header>
        <main className="profile-content">
          {!profile ? (
            <div className="questionnaire">
              {questions.map((q, index) => (
                <div key={index} className="question">
                  <h3 className="question-text">{q.text}</h3>
                  {q.options.map((option, i) => (
                    <label key={i} className="option-label">
                      <input
                        type="radio"
                        name={`question-${index}`}
                        value={i}
                        onChange={(e) => {
                          const newAnswers = [...answers];
                          newAnswers[index] = parseInt(e.target.value);
                          setAnswers(newAnswers);
                        }}
                        required
                      />
                      {option}
                    </label>
                  ))}
                </div>
              ))}
              <button
                className="submit-button"
                onClick={calculateProfile}
                disabled={isLoading || answers.includes(null)}
              >
                {isLoading ? 'Carregando...' : 'Calcular Perfil'}
              </button>
              {error && <p className="error-message">{error}</p>}
            </div>
          ) : (
            <div className="profile-result">
              <h2 className="result-title">Seu Perfil de Investidor</h2>
              <p className="result-text">Perfil: {profile.name}</p>
              <p className="result-text">Nível de Risco: {profile.risk}</p>
              <p className="result-text">Retorno Esperado: {profile.expectedReturn}</p>
              <p className="result-text">Alocação Sugerida: {profile.allocation}</p>
              <div className="chart-container">
                <Bar data={data} options={options} />
              </div>
              <button
                className="reset-button"
                onClick={() => {
                  setAnswers(Array(15).fill(null));
                  setProfile(null);
                  setError(null);
                }}
              >
                Refazer Questionário
              </button>
            </div>
          )}
        </main>
      </div>
    </ErrorBoundary>
  );
}

export default InvestorProfileAnalysis;