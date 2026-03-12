from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .api.data_routes import router as data_router
from .api.analysis_routes import router as analysis_router
from .api.chatbot_routes import router as chatbot_router
from .api.graph_routes import router as graph_router

app = FastAPI(title="B3 API")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Allow your frontend origin
    allow_credentials=True,
    allow_methods=["*"],  # Allow all methods (GET, POST, etc.)
    allow_headers=["*"],  # Allow all headers
)

app.include_router(data_router)
app.include_router(analysis_router)
app.include_router(chatbot_router)
app.include_router(graph_router)

@app.get("/")
async def root():
    return {"message": "Welcome to B3 API"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)