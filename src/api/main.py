
from fastapi import FastAPI

from src.api.routes import router

app = FastAPI(
    title="Wifi-AI Secure API",
    description="AI-assisted Wi-Fi attack detection system",
    version="0.1.0",
)


app.include_router(router)
