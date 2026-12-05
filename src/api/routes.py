from fastapi import APIRouter


router = APIRouter()


@router.get("/")
def root():
    return {
        "name": "Wifi-AI Secure",
        "version": "0.1.0",
        "status": "running",
        "mode": "development",
    }


@router.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "wifi-ai-secure-api",
    }
