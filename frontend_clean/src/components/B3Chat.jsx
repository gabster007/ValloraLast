import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { v4 as uuidv4 } from 'uuid';
import '../B3Chat.css';

function B3Chat() {
  const [sessionId] = useState(uuidv4());
  const [query, setQuery] = useState('');
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const chatOutputRef = useRef(null);

  useEffect(() => {
    if (chatOutputRef.current) {
      chatOutputRef.current.scrollTop = chatOutputRef.current.scrollHeight;
    }
  }, [messages]);

  const handleSend = async () => {
    if (loading || !query.trim()) return;

    const userMessage = { role: 'user', content: query };
    setMessages((prev) => [...prev, userMessage]);
    setQuery('');
    setLoading(true);
    setError('');

    try {
      const response = await axios.post('/api/chat', {
        session_id: sessionId,
        query: query,
      });
      console.log('Chat Response:', response.data);
      const aiMessage = { role: 'assistant', content: response.data.response };
      setMessages((prev) => [...prev, aiMessage]);
      setLoading(false);
    } catch (err) {
      console.error('Error sending chat query:', err);
      setError(`Erro ao enviar mensagem: ${err.response?.data?.detail || err.message}`);
      setLoading(false);
    }
  };

  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="b3chat">
      <div className="b3chat-container">
        <h1>B3Chat</h1>
        <div className="chat-area" ref={chatOutputRef}>
          {messages.length === 0 && (
            <p className="placeholder">Digite uma pergunta, ex: "Qual foi o Ativo Total da Petrobras no ano de 2020?"</p>
          )}
          {messages.map((msg, index) => (
            <div key={index} className={msg.role === 'user' ? 'chat-user' : 'chat-assistant'}>
              <p>{msg.content}</p>
            </div>
          ))}
          {loading && <div className="loader"></div>}
        </div>
        {error && <div className="error">{error}</div>}
        <div className="input-area">
          <textarea
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyPress={handleKeyPress}
            placeholder="Digite sua pergunta..."
            rows="2"
            aria-label="Digite sua pergunta para o B3Chat"
            disabled={loading}
          />
          <button
            onClick={handleSend}
            disabled={loading}
            aria-label={loading ? 'Enviando mensagem' : 'Enviar mensagem'}
          >
            Enviar
          </button>
        </div>
      </div>
    </div>
  );
}

export default B3Chat;