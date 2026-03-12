# app.py
from dash import Dash, html, dcc
import dash
from utils.graph_utils import expand_company, expand_balance_type, expand_year, expand_ds_conta
import json

# Initialize Dash app
app = Dash(__name__, use_pages=True, external_stylesheets=[
    "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/5.15.4/css/all.min.css",
    "/assets/custom.css"
])

# App layout with page container
app.layout = html.Div([
    dcc.Location(id='url', refresh=False),
    dash.page_container
])

# Server routes for graph expansion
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

if __name__ == '__main__':
    app.run(debug=True, dev_tools_hot_reload=True)