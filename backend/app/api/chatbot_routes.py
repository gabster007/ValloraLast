import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from ..services.chatbot_service import ChatbotService, ChatResponse

# Configurar logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

router = APIRouter(prefix="/api", tags=["chatbot"])

class ChatRequest(BaseModel):
    session_id: str
    query: str

@router.post("/chat")
async def chat(request: ChatRequest) -> ChatResponse:
    try:
        logging.info(f"Received chat request: session_id={request.session_id}, query={request.query}")
        response = await ChatbotService.process_query(request.session_id, request.query)
        logging.info(f"Chat response: {response.response}")
        return response
    except Exception as e:
        logging.error(f"Error in chat endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")