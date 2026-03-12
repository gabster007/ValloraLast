import { useEffect, useRef, useState } from 'react';
import { Network } from 'vis-network';
import { DataSet } from 'vis-data';

function KnowledgeGraph() {
  const containerRef = useRef(null);
  const networkRef = useRef(null);
  const [theme, setTheme] = useState('dark');
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let isMounted = true;

    const initializeGraph = async () => {
      if (!containerRef.current) {
        if (isMounted) setError('Container reference is not available.');
        setLoading(false);
        return;
      }

      try {
        const response = await fetch('http://localhost:8000/api/graph/initial', {
          method: 'GET',
          headers: { 'Content-Type': 'application/json' },
        });
        if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
        const { nodes, edges } = await response.json();

        if (!nodes || !edges || nodes.length === 0) {
          throw new Error('No data received from API');
        }

        const limitedNodes = nodes.slice(0, 10);
        const nodeIds = new Set(limitedNodes.map(node => node.id));
        const limitedEdges = edges.filter(edge => nodeIds.has(edge.from) && nodeIds.has(edge.to));

        const data = {
          nodes: new DataSet(limitedNodes.map(node => ({
            ...node,
            x: Math.random() * 800 - 400,
            y: Math.random() * 800 - 400,
            fixed: false,
          }))),
          edges: new DataSet(limitedEdges),
        };

        const options = {
          nodes: {
            shape: 'dot',
            size: (node) => node.size || 10,
            color: { background: (node) => node.color || '#4CAF50' },
          },
          edges: { color: '#6B7280', width: 1 },
          physics: { enabled: false },
          interaction: { dragNodes: true, zoomView: true },
        };

        if (isMounted) {
          networkRef.current = new Network(containerRef.current, data, options);
          networkRef.current.fit();
          networkRef.current.on('click', async (params) => {
            if (params.nodes.length > 0) {
              const nodeId = params.nodes[0];
              const node = data.nodes.get(nodeId);
              let endpoint = '';
              if (node.group === 'company') endpoint = `/api/expand-company/${encodeURIComponent(nodeId)}`;
              else if (node.group === 'balance_type') endpoint = `/api/expand-balance-type/${encodeURIComponent(nodeId)}`;
              else if (node.group === 'year') endpoint = `/api/expand-year/${encodeURIComponent(nodeId)}`;
              else if (node.group === 'ds_conta' && node.vl_conta) endpoint = `/api/expand-ds-conta/${encodeURIComponent(nodeId)}/${encodeURIComponent(node.vl_conta)}`;

              if (endpoint) {
                try {
                  const response = await fetch(`http://localhost:8000${endpoint}`, {
                    method: 'GET',
                    headers: { 'Content-Type': 'application/json' },
                  });
                  if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
                  const { nodes: newNodes, edges: newEdges } = await response.json();
                  if (newNodes.length > 0 || newEdges.length > 0) {
                    data.nodes.update(newNodes.slice(0, 10));
                    data.edges.update(newEdges);
                    networkRef.current.fit();
                  }
                } catch (e) {
                  if (isMounted) setError(`Failed to expand node ${nodeId}: ${e.message}`);
                }
              }
            }
          });
        }
      } catch (e) {
        if (isMounted) {
          setError(`Error loading graph: ${e.message}`);
          console.error('Graph load error:', e);
        }
      } finally {
        if (isMounted) setLoading(false);
      }
    };

    initializeGraph();

    return () => {
      isMounted = false;
      if (networkRef.current) networkRef.current.destroy();
    };
  }, []);

  const toggleTheme = () => {
    setTheme(theme === 'dark' ? 'light' : 'dark');
  };

  return (
    <div className={`w-full h-full rounded-xl ${theme === 'dark' ? 'bg-gray-900' : 'bg-gray-100'}`} style={{ minHeight: 'calc(100vh - 70px)' }}>
      <button
        onClick={toggleTheme}
        className={`absolute top-3 right-3 p-2 rounded-full ${theme === 'dark' ? 'bg-gray-700 text-white' : 'bg-gray-300 text-black'}`}
      >
        {theme === 'dark' ? '🌞' : '🌙'}
      </button>
      {loading ? (
        <div className="flex items-center justify-center h-full text-white">Loading...</div>
      ) : error ? (
        <div className="flex items-center justify-center h-full text-red-500">{error}</div>
      ) : (
        <div ref={containerRef} className="w-full h-full" style={{ position: 'relative' }} />
      )}
    </div>
  );
}

export default KnowledgeGraph;