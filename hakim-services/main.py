from fastapi import FastAPI
from dotenv import load_dotenv
import os

# Load environment variables from .env file
load_dotenv()

app = FastAPI(title="Hakim Shared Services", version="0.1.0")

@app.get("/health")
def health_check():
    """
    A simple endpoint to verify the service is running.
    """
    
    return {"status": "ok"}