from fastapi import APIRouter, HTTPException
from typing import Dict, List
from ..services.graph_service import GraphService

router = APIRouter(prefix="/api", tags=["graph"])

@router.get("/graph/initial")
async def get_initial_graph() -> Dict[str, List[Dict]]:
    try:
        nodes, edges = await GraphService.build_initial_graph()
        return {"nodes": nodes, "edges": edges}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/expand-company/{company}")
async def expand_company(company: str) -> Dict[str, List[Dict]]:
    try:
        result = await GraphService.expand_company(company)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/expand-balance-type/{node_id:path}")
async def expand_balance_type(node_id: str) -> Dict[str, List[Dict]]:
    try:
        result = await GraphService.expand_balance_type(node_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/expand-year/{node_id:path}")
async def expand_year(node_id: str) -> Dict[str, List[Dict]]:
    try:
        result = await GraphService.expand_year(node_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/expand-ds-conta/{node_id:path}/{vl_conta}")
async def expand_ds_conta(node_id: str, vl_conta: str) -> Dict[str, List[Dict]]:
    try:
        result = await GraphService.expand_ds_conta(node_id, vl_conta)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")