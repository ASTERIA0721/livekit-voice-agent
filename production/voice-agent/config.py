import os
from dotenv import load_dotenv

load_dotenv(".env")

# --- LIVEKIT ---
LIVEKIT_URL = os.getenv("LIVEKIT_URL", "ws://localhost:7880")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "secret")

# --- VOICE PIPELINE ---
# "pipeline" = STT + LLM + TTS (económico, recomendado para producción)
# "realtime" = OpenAI Realtime API (baja latencia, mayor costo)
VOICE_PIPELINE = os.getenv("VOICE_PIPELINE", "pipeline").lower()

# --- OPENAI ---
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# --- WEBHOOK ---
# URL a la que se envía POST con la transcripción al finalizar la llamada
WEBHOOK_URL = os.getenv("WEBHOOK_URL")
