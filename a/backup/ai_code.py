import pandas as pd
import networkx as nx
from dash import Dash, html, dcc, Input, Output, State
from langchain_openai import OpenAI
from langchain_core.runnables import RunnableWithMessageHistory
from langchain_core.chat_history import InMemoryChatMessageHistory
from langchain_core.messages import HumanMessage, AIMessage
import json
import re
import logging
import math
import os

# Configurar logging
logging.basicConfig(level=logging.INFO)

# Configuration for local data directory
DATA_DIR = "./data"  # Adjust this to the path where your CSV files are stored

# Ensure data directory exists
if not os.path.exists(DATA_DIR):
    logging.error(f"Data directory {DATA_DIR} does not exist.")
    raise FileNotFoundError(f"Data directory {DATA_DIR} does not exist.")

# Global variables
node_types = {}
node_values = {}
node_levels = {}
company_data_cache = {}

# Fetch unique company names from local CSV files
def fetch_company_names():
    years = range(2010, 2025)
    bpp_files = [f"{DATA_DIR}/dfp_cia_aberta_BPP_con_{year}.csv" for year in years]
    bpa_files = [f"{DATA_DIR}/dfp_cia_aberta_BPA_con_{year}.csv" for year in years]
    all_files = bpp_files + bpa_files
    
    companies = set()
    for file_path in all_files:
        if os.path.exists(file_path):
            try:
                df = pd.read_csv(file_path, encoding="latin1", delimiter=";", on_bad_lines="skip")
                unique_companies = df[df["ORDEM_EXERC"] == "ÚLTIMO"]["DENOM_CIA"].unique()
                companies.update(unique_companies)
                logging.info(f"{file_path}: {len(unique_companies)} empresas únicas encontradas")
            except Exception as e:
                logging.error(f"Erro ao ler {file_path}: {e}")
        else:
            logging.warning(f"Arquivo {file_path} não encontrado.")
    logging.info(f"Total de empresas únicas combinadas: {len(companies)}")
    return sorted(list(companies))  # Sorted for consistent graph layout

# Load data for a specific company, balance type, and year from local CSV
def load_company_data(balance_type, company, year=None):
    year = year or "2024"  # Default to 2024 if no year specified
    file_name = f"dfp_cia_aberta_{balance_type.upper()}_con_{year}.csv"
    file_path = os.path.join(DATA_DIR, file_name)
    cache_key = f"{file_name}_{company}"
    
    if cache_key not in company_data_cache:
        if os.path.exists(file_path):
            try:
                df = pd.read_csv(file_path, encoding="latin1", delimiter=";", on_bad_lines="skip")
                # Filter for the company and last exercise
                query_df = df[
                    (df["ORDEM_EXERC"] == "ÚLTIMO") &
                    (df["DENOM_CIA"].str.contains(f"^{re.escape(company)}$", case=False, na=False))
                ]
                company_data_cache[cache_key] = query_df
                logging.info(f"Carregado {file_path} para {company}: {len(query_df)} linhas")
            except Exception as e:
                logging.error(f"Erro ao ler {file_path}: {e}")
                company_data_cache[cache_key] = pd.DataFrame()
        else:
            logging.error(f"Arquivo {file_path} não encontrado.")
            company_data_cache[cache_key] = pd.DataFrame()
    return company_data_cache[cache_key]

# Build initial graph with all unique companies
def build_initial_graph(companies):
    global node_types, node_values, node_levels
    G = nx.DiGraph()
    node_types.clear()
    node_values.clear()
    node_levels.clear()
    
    # Add "CVM Brain" with fixed position at center
    G.add_node("CVM Brain", type="root", physics=False, x=0, y=0)
    node_types["CVM Brain"] = "root"
    node_values["CVM Brain"] = 0
    node_levels["CVM Brain"] = 0
    
    # Position companies in a circle around "CVM Brain"
    radius = 300
    num_companies = len(companies)
    for i, company in enumerate(companies):
        angle = 2 * math.pi * i / num_companies
        x = radius * math.cos(angle)
        y = radius * math.sin(angle)
        G.add_node(company, type="company", x=x, y=y, physics=True)
        G.add_edge("CVM Brain", company)
        node_types[company] = "company"
        node_values[company] = 0
        node_levels[company] = 1
    
    return G

# Expand a company to show BPP/BPA
def expand_company(company):
    global node_types, node_values, node_levels
    nodes = []
    edges = []
    
    for balance_type in ["BPP", "BPA"]:
        balance_node = f"{company}_{balance_type}"
        nodes.append({"id": balance_node, "label": balance_type, "group": "balance_type", "size": 20, "color": "#2196F3"})
        edges.append({"from": company, "to": balance_node})
        node_types[balance_node] = "balance_type"
        node_values[balance_node] = 0
        node_levels[balance_node] = 2
    
    return {"nodes": nodes, "edges": edges}

# Expand balance type to show years
def expand_balance_type(company, balance_type):
    global node_types, node_values, node_levels
    nodes = []
    edges = []
    
    years_added = set()
    for year in range(2010, 2025):
        file_path = f"{DATA_DIR}/dfp_cia_aberta_{balance_type}_con_{year}.csv"
        if os.path.exists(file_path):
            try:
                df = pd.read_csv(file_path, encoding="latin1", delimiter=";", on_bad_lines="skip")
                if df[
                    (df["DENOM_CIA"].str.contains(f"^{re.escape(company)}$", case=False, na=False)) &
                    (df["ORDEM_EXERC"] == "ÚLTIMO")
                ].shape[0] > 0:
                    year_node = f"{company}_{balance_type}_{year}"
                    nodes.append({"id": year_node, "label": str(year), "group": "year", "size": 15, "color": "#FF9800"})
                    edges.append({"from": f"{company}_{balance_type}", "to": year_node})
                    node_types[year_node] = "year"
                    node_values[year_node] = 0
                    node_levels[year_node] = 3
                    years_added.add(year)
            except Exception as e:
                logging.error(f"Erro ao ler {file_path}: {e}")
    
    return {"nodes": nodes, "edges": edges}

# Expand a year to show DS_CONTA
def expand_year(company, balance_type, year):
    global node_types, node_values, node_levels
    nodes = []
    edges = []
    
    df = load_company_data(balance_type, company, year)
    if not df.empty:
        for _, row in df.iterrows():
            ds_conta = row['DS_CONTA']
            cd_conta = row['CD_CONTA']
            ds_node = f"{company}_{balance_type}_{year}_{cd_conta}"
            nodes.append({
                "id": ds_node,
                "label": ds_conta,  # Use DS_CONTA for readable labels
                "group": "ds_conta",
                "vl_conta": row['VL_CONTA'],
                "size": 10,
                "color": "#9C27B0"
            })
            edges.append({"from": f"{company}_{balance_type}_{year}", "to": ds_node})
            node_types[ds_node] = "ds_conta"
            node_values[ds_node] = float(row['VL_CONTA'])
            node_levels[ds_node] = 4
    
    return {"nodes": nodes, "edges": edges}

# Expand DS_CONTA to show VL_CONTA
def expand_ds_conta(company, balance_type, year, cd_conta, vl_conta):
    global node_types, node_values, node_levels
    nodes = []
    edges = []
    
    ds_node = f"{company}_{balance_type}_{year}_{cd_conta}"
    vl_node = f"{ds_node}_Value_{vl_conta}"
    nodes.append({
        "id": vl_node,
        "label": f"R$ {vl_conta}",
        "group": "vl_conta",
        "size": 8,
        "color": "#F44336"
    })
    edges.append({"from": ds_node, "to": vl_node})
    node_types[vl_node] = "vl_conta"
    node_values[vl_node] = float(vl_conta)
    node_levels[vl_node] = 5
    
    return {"nodes": nodes, "edges": edges}

# Convert graph to Vis.js format
def graph_to_visjs(G):
    nodes = []
    edges = []
    color_map = {
        "root": "#FFD700",
        "company": "#4CAF50",
        "balance_type": "#2196F3",
        "year": "#FF9800",
        "ds_conta": "#9C27B0",
        "vl_conta": "#F44336"
    }
    
    for node in G.nodes():
        level = node_levels.get(node, 0)
        size = 30 if node == "CVM Brain" else 10
        node_type = node_types.get(node, "unknown")
        node_data = {
            "id": node,
            "label": node,
            "group": node_type,
            "size": size,
            "color": color_map.get(node_type, "#FFFFFF")
        }
        if node == "CVM Brain":
            node_data["physics"] = False
            node_data["x"] = 0
            node_data["y"] = 0
        else:
            node_data["physics"] = True
            node_data["x"] = G.nodes[node].get("x", 0)
            node_data["y"] = G.nodes[node].get("y", 0)
        nodes.append(node_data)
    for edge in G.edges():
        edges.append({"from": edge[0], "to": edge[1], "color": {"color": "#B0BEC5"}})
    
    return nodes, edges

# Setup chatbot
def setup_chatbot():
    # Replace with your OpenAI API key
    os.environ["OPENAI_API_KEY"] = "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"
    llm = OpenAI(temperature=0.7)
    chat_history = InMemoryChatMessageHistory()
    conversation = RunnableWithMessageHistory(
        runnable=llm,
        get_session_history=lambda session_id: chat_history
    )
    return conversation, chat_history

# Dash app
app = Dash(__name__, external_stylesheets=["https://cdnjs.cloudflare.com/ajax/libs/font-awesome/5.15.4/css/all.min.css"])

def main():
    companies = fetch_company_names()
    if not companies:
        logging.error("Nenhuma empresa encontrada nos arquivos.")
        return
    
    G = build_initial_graph(companies)
    nodes, edges = graph_to_visjs(G)
    chatbot, chat_history = setup_chatbot()
    
    app.layout = html.Div([
        html.Div([
            html.H1("CVM AI Brain", style={'color': '#FFFFFF', 'fontSize': '24px', 'margin': '0'}),
            html.Div([
                dcc.Input(id='company-filter', type='text', placeholder='Buscar empresa...', style={'padding': '8px', 'borderRadius': '20px', 'border': 'none', 'width': '200px', 'backgroundColor': '#333', 'color': '#FFF'}),
                html.Button('Filtrar', id='filter-button', n_clicks=0, style={'padding': '8px 16px', 'borderRadius': '20px', 'backgroundColor': '#4CAF50', 'color': '#FFF', 'border': 'none', 'marginLeft': '10px'}),
            ], style={'display': 'flex', 'alignItems': 'center'})
        ], style={'backgroundColor': '#212121', 'padding': '20px', 'display': 'flex', 'justifyContent': 'space-between', 'alignItems': 'center'}),
        
        html.Div([
            html.Div([
                html.H2("Knowledge Graph", style={'color': '#FFFFFF', 'fontSize': '20px', 'marginBottom': '10px'}),
                html.Iframe(id='network-iframe', srcDoc=f"""
                    <!DOCTYPE html>
                    <html>
                    <head>
                        <script src="https://visjs.github.io/vis-network/standalone/umd/vis-network.min.js"></script>
                        <style>html, body, #mynetwork {{width: 100%; height: 100%; margin: 0; background-color: #424242;}}</style>
                    </head>
                    <body>
                        <div id="mynetwork"></div>
                        <script>
                            var nodes = {json.dumps(nodes)};
                            var edges = {json.dumps(edges)};
                            var container = document.getElementById('mynetwork');
                            var data = {{nodes: new vis.DataSet(nodes), edges: new vis.DataSet(edges)}};
                            var options = {{
                                nodes: {{
                                    shape: 'dot',
                                    font: {{size: 12, color: '#FFFFFF'}},
                                    scaling: {{min: 5, max: 15}}
                                }},
                                edges: {{
                                    smooth: {{type: 'continuous'}},
                                    color: {{color: '#B0BEC5'}}
                                }},
                                physics: {{
                                    forceAtlas2Based: {{
                                        gravitationalConstant: -200,
                                        centralGravity: 0.005,
                                        springLength: 150,
                                        springConstant: 0.05
                                    }},
                                    maxVelocity: 3,
                                    minVelocity: 0.05,
                                    solver: 'forceAtlas2Based',
                                    stabilization: {{iterations: 100}},
                                    timestep: 0.3
                                }},
                                interaction: {{
                                    dragNodes: true,
                                    zoomView: true,
                                    dragView: true,
                                    hover: true,
                                    selectConnectedEdges: false,
                                    zoomSpeed: 0.5
                                }}
                            }};
                            var network = new vis.Network(container, data, options);
                            var initialNodes = JSON.parse(JSON.stringify(nodes));
                            var initialEdges = JSON.parse(JSON.stringify(edges));
                            
                            // Desativar física inicialmente para carregar em círculo
                            network.setOptions({{ physics: {{ enabled: false }} }});
                            
                            // Após estabilização, ativar física para movimento lento
                            network.on("stabilized", function() {{
                                network.setOptions({{
                                    physics: {{
                                        enabled: true,
                                        forceAtlas2Based: {{
                                            gravitationalConstant: -200,
                                            centralGravity: 0.005,
                                            springLength: 150,
                                            springConstant: 0.05
                                        }},
                                        maxVelocity: 3,
                                        minVelocity: 0.05,
                                        solver: 'forceAtlas2Based',
                                        timestep: 0.3
                                    }}
                                }});
                            }});
                            
                            function focusOnNode(nodeId) {{
                                // Restaurar tamanhos e cores padrão para todos os nós
                                data.nodes.update(data.nodes.get().map(node => ({{
                                    id: node.id,
                                    size: node.group === 'root' ? 30 : (node.group === 'company' ? 10 : (node.group === 'balance_type' ? 20 : (node.group === 'year' ? 15 : (node.group === 'ds_conta' ? 10 : 8)))),
                                    color: node.group === 'root' ? '#FFD700' : (node.group === 'company' ? '#4CAF50' : (node.group === 'balance_type' ? '#2196F3' : (node.group === 'year' ? '#FF9800' : (node.group === 'ds_conta' ? '#9C27B0' : '#F44336'))))
                                }})));
                                
                                // Destacar o nó clicado e seus filhos
                                var connectedNodes = network.getConnectedNodes(nodeId, 'to');
                                connectedNodes.push(nodeId);
                                data.nodes.update({{ id: nodeId, size: 40, color: '#FFFFFF' }});
                                connectedNodes.forEach(childId => {{
                                    data.nodes.update({{ id: childId, size: 25, color: '#FFFF99' }});
                                }});
                                
                                network.focus(nodeId, {{ scale: 1.2, animation: {{ duration: 1000, easingFunction: 'easeInOutQuad' }} }});
                                network.selectNodes([nodeId]);
                            }}
                            
                            function resetGraph() {{
                                // Restaurar tamanhos e cores padrão
                                data.nodes.update(data.nodes.get().map(node => ({{
                                    id: node.id,
                                    size: node.group === 'root' ? 30 : (node.group === 'company' ? 10 : (node.group === 'balance_type' ? 20 : (node.group === 'year' ? 15 : (node.group === 'ds_conta' ? 10 : 8)))),
                                    color: node.group === 'root' ? '#FFD700' : (node.group === 'company' ? '#4CAF50' : (node.group === 'balance_type' ? '#2196F3' : (node.group === 'year' ? '#FF9800' : (node.group === 'ds_conta' ? '#9C27B0' : '#F44336'))))
                                }})));
                                network.fit({{ animation: {{ duration: 1000, easingFunction: 'easeInOutQuad' }} }});
                            }}
                            
                            function expandAndFocus(company, year, balanceType, dsConta, vlConta) {{
                                if (!data.nodes.get(company)) {{
                                    console.log("Empresa não encontrada no grafo: " + company);
                                    return;
                                }}
                                fetch('/expand-company/' + encodeURIComponent(company))
                                    .then(response => response.json())
                                    .then(result => {{
                                        result.nodes.forEach(n => data.nodes.update(n));
                                        result.edges.forEach(e => data.edges.update(e));
                                        if (balanceType && year) {{
                                            var balanceNode = company + '_' + balanceType;
                                            fetch('/expand-balance-type/' + encodeURIComponent(balanceNode))
                                                .then(response => response.json())
                                                .then(result => {{
                                                    result.nodes.forEach(n => data.nodes.update(n));
                                                    result.edges.forEach(e => data.edges.update(e));
                                                    var yearNode = balanceNode + '_' + year;
                                                    if (dsConta && vlConta) {{
                                                        fetch('/expand-year/' + encodeURIComponent(yearNode))
                                                            .then(response => response.json())
                                                            .then(result => {{
                                                                result.nodes.forEach(n => data.nodes.update(n));
                                                                result.edges.forEach(e => data.edges.update(e));
                                                                var dsNode = yearNode + '_' + dsConta;
                                                                fetch('/expand-ds-conta/' + encodeURIComponent(dsNode) + '/' + vlConta)
                                                                    .then(response => response.json())
                                                                    .then(result => {{
                                                                        result.nodes.forEach(n => data.nodes.update(n));
                                                                        result.edges.forEach(e => data.edges.update(e));
                                                                        focusOnNode(dsNode + '_Value_' + vlConta);
                                                                    }}).catch(err => console.error("Erro ao expandir DS_CONTA: " + err));
                                                            }}).catch(err => console.error("Erro ao expandir ano: " + err));
                                                    }} else {{
                                                        focusOnNode(yearNode);
                                                    }}
                                                }}).catch(err => console.error("Erro ao expandir balance type: " + err));
                                        }} else {{
                                            focusOnNode(company);
                                        }}
                                    }}).catch(err => console.error("Erro ao expandir empresa: " + err));
                            }}
                            
                            network.on("click", function(params) {{
                                if (params.nodes.length > 0) {{
                                    var nodeId = params.nodes[0];
                                    var node = data.nodes.get(nodeId);
                                    if (node.group === 'company') {{
                                        fetch('/expand-company/' + encodeURIComponent(nodeId))
                                            .then(response => response.json())
                                            .then(result => {{
                                                result.nodes.forEach(n => data.nodes.update(n));
                                                result.edges.forEach(e => data.edges.update(e));
                                                focusOnNode(nodeId);
                                            }}).catch(err => console.error("Erro ao expandir empresa: " + err));
                                    }} else if (node.group === 'balance_type') {{
                                        fetch('/expand-balance-type/' + encodeURIComponent(nodeId))
                                            .then(response => response.json())
                                            .then(result => {{
                                                result.nodes.forEach(n => data.nodes.update(n));
                                                result.edges.forEach(e => data.edges.update(e));
                                                focusOnNode(nodeId);
                                            }}).catch(err => console.error("Erro ao expandir balance type: " + err));
                                    }} else if (node.group === 'year') {{
                                        fetch('/expand-year/' + encodeURIComponent(nodeId))
                                            .then(response => response.json())
                                            .then(result => {{
                                                result.nodes.forEach(n => data.nodes.update(n));
                                                result.edges.forEach(e => data.edges.update(e));
                                                focusOnNode(nodeId);
                                            }}).catch(err => console.error("Erro ao expandir ano: " + err));
                                    }} else if (node.group === 'ds_conta') {{
                                        fetch('/expand-ds-conta/' + encodeURIComponent(nodeId) + '/' + node.vl_conta)
                                            .then(response => response.json())
                                            .then(result => {{
                                                result.nodes.forEach(n => data.nodes.update(n));
                                                result.edges.forEach(e => data.edges.update(e));
                                                focusOnNode(nodeId + '_Value_' + node.vl_conta);
                                            }}).catch(err => console.error("Erro ao expandir DS_CONTA: " + err));
                                    }} else {{
                                        focusOnNode(nodeId);
                                    }}
                                }} else {{
                                    resetGraph();
                                }}
                            }});
                            
                            network.on("doubleClick", function(params) {{
                                resetGraph();
                            }});
                            
                            window.focusOnNode = focusOnNode;
                            window.expandAndFocus = expandAndFocus;
                            window.isIframeReady = true;
                        </script>
                    </body>
                    </html>
                """, style={'width': '100%', 'height': '400px', 'border': 'none', 'backgroundColor': '#424242', 'borderRadius': '10px', 'boxShadow': '0 4px 8px rgba(0,0,0,0.3)'}),
            ], style={'flex': '2', 'padding': '20px'}),
            
            html.Div([
                html.H2("Chat", style={'color': '#FFFFFF', 'fontSize': '20px', 'marginBottom': '10px'}),
                html.Div(id='chat-output', style={'height': '300px', 'overflowY': 'auto', 'backgroundColor': '#333', 'borderRadius': '10px', 'padding': '10px', 'boxShadow': '0 4px 8px rgba(0,0,0,0.3)', 'color': '#FFF'}),
                dcc.Textarea(id='input-box', placeholder='Digite sua pergunta (ex: Qual foi o Ativo Total da Petrobras no ano de 2020?)', style={'width': '100%', 'height': '80px', 'marginTop': '10px', 'padding': '10px', 'borderRadius': '10px', 'border': '1px solid #555', 'backgroundColor': '#333', 'color': '#FFF'}),
                html.Button('Enviar', id='send-button', n_clicks=0, style={'width': '100%', 'padding': '10px', 'backgroundColor': '#4CAF50', 'color': '#FFF', 'border': 'none', 'borderRadius': '10px', 'marginTop': '10px'}),
                dcc.Input(id='focus-node-id', type='text', value='', style={'display': 'none'})
            ], style={'flex': '1', 'padding': '20px'})
        ], style={'display': 'flex', 'maxWidth': '1200px', 'margin': '0 auto'})
    ], style={'backgroundColor': '#424242', 'minHeight': '100vh', 'fontFamily': 'Arial, sans-serif'})

    @app.server.route('/expand-company/<path:company>')
    def expand_company_route(company):
        result = expand_company(company)
        return json.dumps(result)

    @app.server.route('/expand-balance-type/<path:node_id>')
    def expand_balance_type_route(node_id):
        parts = node_id.split('_')
        if len(parts) >= 2:
            company = parts[0]
            balance_type = parts[1]
            result = expand_balance_type(company, balance_type)
            return json.dumps(result)
        return json.dumps({"nodes": [], "edges": []})

    @app.server.route('/expand-year/<path:node_id>')
    def expand_year_route(node_id):
        parts = node_id.split('_')
        if len(parts) >= 3:
            company = parts[0]
            balance_type = parts[1]
            year = parts[2]
            result = expand_year(company, balance_type, year)
            return json.dumps(result)
        return json.dumps({"nodes": [], "edges": []})

    @app.server.route('/expand-ds-conta/<path:node_id>/<vl_conta>')
    def expand_ds_conta_route(node_id, vl_conta):
        parts = node_id.split('_')
        if len(parts) >= 4:
            company = parts[0]
            balance_type = parts[1]
            year = parts[2]
            cd_conta = '_'.join(parts[3:])
            result = expand_ds_conta(company, balance_type, year, cd_conta, vl_conta)
            return json.dumps(result)
        return json.dumps({"nodes": [], "edges": []})

    @app.callback(
        [Output('chat-output', 'children'),
         Output('focus-node-id', 'value')],
        [Input('send-button', 'n_clicks'),
         Input('filter-button', 'n_clicks')],
        [State('input-box', 'value'),
         State('company-filter', 'value')]
    )
    def update_output(send_clicks, filter_clicks, user_input, company_filter):
        focus_node_id = ""
        response = ""
        
        if send_clicks and user_input:
            # Updated regex to be more flexible with input variations
            match = re.search(r"Qual foi o\s*(.+?)\s*(?:da|de)\s*(.+?)\s*(?:no ano\s*(?:de)?\s*|\(?\s*)(\d{4})\s*\)?", user_input, re.IGNORECASE)
            if match:
                ds_conta_query, company, year = match.group(1).strip(), match.group(2).strip(), match.group(3).strip()
                found = False
                for balance_type in ["BPA", "BPP"]:
                    try:
                        df = load_company_data(balance_type, company, year)
                        if not df.empty:
                            # Case-insensitive and partial match for company
                            company_match = df['DENOM_CIA'].str.contains(re.escape(company), case=False, na=False)
                            if company_match.any():
                                # Case-insensitive and partial match for DS_CONTA
                                account_data = df[df['DS_CONTA'].str.contains(re.escape(ds_conta_query), case=False, na=False)]
                                if not account_data.empty:
                                    value = account_data['VL_CONTA'].iloc[0]
                                    cd_conta = account_data['CD_CONTA'].iloc[0]
                                    ds_conta = account_data['DS_CONTA'].iloc[0]
                                    exact_company = account_data['DENOM_CIA'].iloc[0]
                                    focus_node_id = f"expand:{exact_company}:{year}:{balance_type}:{cd_conta}:{value}"
                                    response = f"O {ds_conta} da {exact_company} em {year} foi R$ {value:,.2f} mil ({balance_type})"
                                    found = True
                                    break
                    except Exception as e:
                        logging.warning(f"Erro ao buscar dados para {balance_type} de {company} ({year}): {e}")
                if not found:
                    response = f"Dados não encontrados para '{ds_conta_query}' da '{company}' em {year}. Verifique o nome da empresa, a conta ou os dados disponíveis."
            else:
                chat_history.add_message(HumanMessage(content=user_input))
                try:
                    response = chatbot.invoke(user_input, config={"configurable": {"session_id": "default"}})
                    chat_history.add_message(AIMessage(content=response))
                    response += " (Fonte: conhecimento geral da IA, não dos arquivos)"
                except Exception as e:
                    logging.error(f"Erro no chatbot: {e}")
                    response = "Erro ao processar a pergunta."
            return html.Div([html.P(f"Você: {user_input}", style={'margin': '5px 0'}), html.P(f"AI: {response}", style={'color': '#4CAF50'})]), focus_node_id
        
        if filter_clicks and company_filter:
            exact_company = next((c for c in companies if company_filter.lower() in c.lower()), company_filter)
            focus_node_id = f"expand:{exact_company}"
            response = f"Filtrado para {exact_company}"
            return html.P(response), focus_node_id
        
        return "", ""

    app.clientside_callback(
        """
        function(focusNodeId) {
            const iframe = document.getElementById('network-iframe');
            if (iframe && iframe.contentWindow && iframe.contentWindow.isIframeReady && focusNodeId) {
                if (focusNodeId.startsWith('expand:')) {
                    var parts = focusNodeId.split(':');
                    var company = parts[1];
                    var year = parts[2] || null;
                    var balanceType = parts[3] || null;
                    var dsConta = parts[4] || null;
                    var vlConta = parts[5] || null;
                    iframe.contentWindow.expandAndFocus(company, year, balanceType, dsConta, vlConta);
                } else {
                    iframe.contentWindow.focusOnNode(focusNodeId);
                }
            }
            return null;
        }
        """,
        Output('network-iframe', 'id'),
        Input('focus-node-id', 'value')
    )

    app.run(debug=True, dev_tools_hot_reload=False)

if __name__ == "__main__":
    main()