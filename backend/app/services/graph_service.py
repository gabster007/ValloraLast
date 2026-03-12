import logging
from typing import Dict, List, Tuple
from ..services.data_service import DataService, FinancialData
from datetime import datetime
import json
import os

# Configurar logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class GraphNode:
    def __init__(self, id: str, label: str, group: str, **kwargs):
        self.id = id
        self.label = label
        self.group = group
        self.kwargs = kwargs

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "label": self.label,
            "group": self.group,
            **self.kwargs
        }

class GraphEdge:
    def __init__(self, from_id: str, to_id: str, **kwargs):
        self.from_id = from_id
        self.to_id = to_id
        self.kwargs = kwargs

    def to_dict(self) -> Dict:
        return {
            "from": self.from_id,
            "to": self.to_id,
            **self.kwargs
        }

class GraphService:
    @staticmethod
    async def build_initial_graph() -> Tuple[List[Dict], List[Dict]]:
        """Build the initial graph with a root node and company nodes."""
        try:
            companies = await DataService.get_all_companies()
            if not companies:
                logging.error("No companies found")
                return [], []

            nodes = [
                GraphNode(
                    id="root",
                    label="B3 Companies",
                    group="root",
                    color="#FFD700",
                    size=30
                ).to_dict()
            ]
            edges = []

            for company in companies:
                node_id = company
                nodes.append(
                    GraphNode(
                        id=node_id,
                        label=company,
                        group="company",
                        color="#4CAF50",
                        size=10
                    ).to_dict()
                )
                edges.append(
                    GraphEdge(
                        from_id="root",
                        to_id=node_id
                    ).to_dict()
                )

            logging.info(f"Built initial graph with {len(nodes)} nodes and {len(edges)} edges")
            return nodes, edges
        except Exception as e:
            logging.error(f"Error building initial graph: {str(e)}")
            return [], []

    @staticmethod
    async def expand_company(company: str) -> Dict[str, List[Dict]]:
        """Expand a company node to show balance types (BPA, BPP, DRE)."""
        try:
            balance_types = ["BPA", "BPP", "DRE"]
            nodes = []
            edges = []

            for balance_type in balance_types:
                node_id = f"{company}_{balance_type}"
                nodes.append(
                    GraphNode(
                        id=node_id,
                        label=balance_type,
                        group="balance_type",
                        color="#2196F3",
                        size=20
                    ).to_dict()
                )
                edges.append(
                    GraphEdge(
                        from_id=company,
                        to_id=node_id
                    ).to_dict()
                )

            logging.info(f"Expanded company {company} with {len(nodes)} nodes")
            return {"nodes": nodes, "edges": edges}
        except Exception as e:
            logging.error(f"Error expanding company {company}: {str(e)}")
            return {"nodes": [], "edges": []}

    @staticmethod
    async def expand_balance_type(node_id: str) -> Dict[str, List[Dict]]:
        """Expand a balance type node to show available years."""
        try:
            parts = node_id.split("_")
            if len(parts) < 2:
                logging.error(f"Invalid node_id format: {node_id}")
                return {"nodes": [], "edges": []}

            company, balance_type = parts[0], parts[1]
            # Assume years from 2010 to current year (adjust based on your data)
            current_year = datetime.now().year
            years = list(range(2010, current_year + 1))
            nodes = []
            edges = []

            for year in years:
                year_node_id = f"{node_id}_{year}"
                nodes.append(
                    GraphNode(
                        id=year_node_id,
                        label=str(year),
                        group="year",
                        color="#FF9800",
                        size=15
                    ).to_dict()
                )
                edges.append(
                    GraphEdge(
                        from_id=node_id,
                        to_id=year_node_id
                    ).to_dict()
                )

            logging.info(f"Expanded balance type {node_id} with {len(nodes)} nodes")
            return {"nodes": nodes, "edges": edges}
        except Exception as e:
            logging.error(f"Error expanding balance type {node_id}: {str(e)}")
            return {"nodes": [], "edges": []}

    @staticmethod
    async def expand_year(node_id: str) -> Dict[str, List[Dict]]:
        """Expand a year node to show accounts (DS_CONTA)."""
        try:
            parts = node_id.split("_")
            if len(parts) < 3:
                logging.error(f"Invalid node_id format: {node_id}")
                return {"nodes": [], "edges": []}

            company, balance_type, year = parts[0], parts[1], parts[2]
            try:
                data = await DataService.get_financial_data(balance_type, company, int(year))
            except Exception as e:
                logging.warning(f"No data found for {company} {balance_type} {year}: {str(e)}")
                return {"nodes": [], "edges": []}

            nodes = []
            edges = []

            for item in data:
                ds_conta = item.DS_CONTA
                cd_conta = item.CD_CONTA
                vl_conta = item.VL_CONTA
                ds_node_id = f"{node_id}_{cd_conta}"
                nodes.append(
                    GraphNode(
                        id=ds_node_id,
                        label=ds_conta,
                        group="ds_conta",
                        color="#9C27B0",
                        size=10,
                        vl_conta=vl_conta  # Store value for expansion
                    ).to_dict()
                )
                edges.append(
                    GraphEdge(
                        from_id=node_id,
                        to_id=ds_node_id
                    ).to_dict()
                )

            logging.info(f"Expanded year {node_id} with {len(nodes)} nodes")
            return {"nodes": nodes, "edges": edges}
        except Exception as e:
            logging.error(f"Error expanding year {node_id}: {str(e)}")
            return {"nodes": [], "edges": []}

    @staticmethod
    async def expand_ds_conta(node_id: str, vl_conta: str) -> Dict[str, List[Dict]]:
        """Expand a DS_CONTA node to show its value."""
        try:
            value_node_id = f"{node_id}_Value_{vl_conta}"
            nodes = [
                GraphNode(
                    id=value_node_id,
                    label=f"R$ {float(vl_conta):,.2f} mil",
                    group="value",
                    color="#F44336",
                    size=8
                ).to_dict()
            ]
            edges = [
                GraphEdge(
                    from_id=node_id,
                    to_id=value_node_id
                ).to_dict()
            ]

            logging.info(f"Expanded DS_CONTA {node_id} with value node")
            return {"nodes": nodes, "edges": edges}
        except Exception as e:
            logging.error(f"Error expanding DS_CONTA {node_id}: {str(e)}")
            return {"nodes": [], "edges": []}