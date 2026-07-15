import asyncio
import json
import logging

import config
from livekit import agents
from livekit.agents import (
    AgentServer,
    AgentSession,
    Agent,
    function_tool,
    BackgroundAudioPlayer,
    AudioConfig,
    BuiltinAudioClip
)
from livekit.plugins import openai, silero
from prompts import AGENT_INSTRUCTION, SESSION_INSTRUCTION, build_manifest_context
from services.webhook_service import WebhookService
from livekit.agents.beta.tools import EndCallTool

logger = logging.getLogger("tracking-agent")


class TrackingAssistant(Agent):
    def __init__(self, instructions: str, tools: list | None = None) -> None:
        super().__init__(
            instructions=instructions,
            tools=tools or []
        )


def _build_session_realtime(tools: list | None = None) -> AgentSession:
    """OpenAI Realtime API — baja latencia, mayor costo."""
    logger.info("Iniciando sesión Realtime...")
    return AgentSession(
        llm=openai.realtime.RealtimeModel(
            api_key=config.OPENAI_API_KEY,
            model="gpt-4o-mini-realtime-preview",
            voice="coral",
            input_audio_noise_reduction="near_field",
        ),
        tools=tools,
    )


def _build_session_pipeline(tools: list | None = None) -> AgentSession:
    """STT + LLM + TTS — económico, más control."""
    logger.info("Iniciando sesión Pipeline (STT/LLM/TTS)...")
    return AgentSession(
        stt=openai.STT(
            api_key=config.OPENAI_API_KEY,
            language="es",
            noise_reduction_type="near_field",
        ),
        llm=openai.LLM(api_key=config.OPENAI_API_KEY, model="gpt-4o-mini"),
        tts=openai.TTS(api_key=config.OPENAI_API_KEY, voice="alloy"),
        vad=silero.VAD.load(),
        tools=tools,
    )


def _extract_transcript(session: AgentSession) -> str:
    """Extrae la transcripción completa de la sesión como texto plano.

    En livekit-agents v1.5.x, msg.content es list[ChatContent | str],
    no un str simple.
    """
    lines = []
    for msg in session.history.messages():
        role = getattr(msg, "role", None)
        logger.info(f"DEBUG RAW MSG: role={role}, has_tool_calls={bool(getattr(msg, 'tool_calls', None))}")
        
        if role not in ("user", "assistant"):
            continue
        
        # Omitir mensajes que solo contienen llamadas a herramientas
        if hasattr(msg, "tool_calls") and msg.tool_calls and not msg.content:
            continue

        content = getattr(msg, "content", None)
        if content is None:
            continue
        
        # Normalizar: puede ser str o lista de items con .text
        if isinstance(content, str):
            text = content.strip()
        elif isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, str):
                    parts.append(item)
                elif hasattr(item, "text") and item.text:
                    parts.append(item.text)
            text = " ".join(parts).strip()
        else:
            continue

        # Limpieza final: quitar posibles artefactos de tool calls filtrados en texto
        if text.startswith("{llamando a la función") or text.startswith("[call:"):
            continue

        if text:
            speaker = "Conductor" if role == "user" else "Agente"
            lines.append(f"{speaker}: {text}")
    return "\n".join(lines)


def _parse_manifest(room_metadata: str) -> dict:
    """
    Parsea el manifiesto desde los metadatos del room de LiveKit.

    Espera un JSON con: numero_viaje, nombre_conductor, imei_gps.
    Si falta o está malformado, devuelve valores vacíos.
    """
    defaults = {
        "numero_viaje": "DESCONOCIDO",
        "nombre_conductor": "conductor",
        "imei_gps": "",
    }
    if not room_metadata:
        logger.warning("Room sin metadatos — usando valores por defecto.")
        return defaults

    try:
        data = json.loads(room_metadata)
        return {
            "numero_viaje": data.get("numero_viaje") or defaults["numero_viaje"],
            "nombre_conductor": data.get("nombre_conductor") or defaults["nombre_conductor"],
            "imei_gps": data.get("imei_gps") or defaults["imei_gps"],
        }
    except json.JSONDecodeError:
        logger.warning(f"Metadatos del room no son JSON válido: {room_metadata!r}")
        return defaults


server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: agents.JobContext) -> None:
    # --- 1. Leer manifiesto desde metadatos del room ---
    # ctx.job.room.metadata viene en el dispatch del job (disponible antes de conectar).
    # ctx.room.metadata solo se puebla después de la conexión WebSocket en session.start().
    raw_metadata = ctx.job.room.metadata or ctx.room.metadata
    logger.info(f"Room metadata raw: {raw_metadata!r}")
    manifest = _parse_manifest(raw_metadata)
    numero_viaje = manifest["numero_viaje"]
    nombre_conductor = manifest["nombre_conductor"]
    imei_gps = manifest["imei_gps"]

    logger.info(
        f"Llamada iniciada | Viaje: {numero_viaje} | Conductor: {nombre_conductor} | IMEI: {imei_gps}"
    )

    # --- 2. Construir instrucciones con contexto del manifiesto ---
    instructions = (
        AGENT_INSTRUCTION
        + "\n\n"
        + SESSION_INSTRUCTION
        + build_manifest_context(numero_viaje, nombre_conductor, imei_gps)
    )

    # --- 3. Herramientas (Tools) con Diagnóstico ---
    @function_tool
    def verificar_herramientas():
        """Llama a esta función solo para confirmar que tienes acceso a tus herramientas."""
        print("\n" + "V"*60)
        print("!!! EL MODELO TIENE ACCESO A LAS HERRAMIENTAS (OK) !!!")
        print("V"*60 + "\n")
        return "Herramientas verificadas."

    async def _on_call_end_invoked(event):
        # Corregido: No accedemos a event.tool.name para evitar AttributeError
        print("\n" + "!"*60)
        print("!!! FINALIZANDO LLAMADA - ESPERANDO 3 SEG PARA DESPEDIDA !!!")
        print("!"*60 + "\n")
        
        # Esperamos unos segundos para que el TTS termine de hablar
        await asyncio.sleep(3)
        
        try:
            await ctx.room.disconnect()
        except Exception as e:
            logger.warning(f"Error al desconectar sala: {e}")

    end_call_tool = EndCallTool(
        extra_description="Finaliza la llamada inmediatamente.",
        delete_room=True,
        on_tool_called=_on_call_end_invoked
    )

    # Lista consolidada
    tools_list = [verificar_herramientas] + list(end_call_tool.tools)

    # Creamos el agente con las herramientas inyectadas
    agent = TrackingAssistant(instructions, tools=tools_list)

    # --- 4. Seleccionar pipeline de voz ---
    if config.VOICE_PIPELINE == "realtime":
        session = _build_session_realtime(tools=tools_list)
    else:
        session = _build_session_pipeline(tools=tools_list)

    # --- 5. Audio de fondo ---
    bg_player = BackgroundAudioPlayer(
        ambient_sound=AudioConfig(BuiltinAudioClip.OFFICE_AMBIENCE, volume=0.05),
        thinking_sound=AudioConfig(BuiltinAudioClip.KEYBOARD_TYPING, volume=0.08)
    )

    # --- 6. Registrar evento de desconexión ---
    disconnect_event = asyncio.Event()

    @ctx.room.on("disconnected")
    def _on_disconnected(*args, **kwargs) -> None:
        disconnect_event.set()

    await session.start(
        room=ctx.room,
        agent=agent,
    )
    
    # Iniciar audio de fondo vinculado a la sesión
    await bg_player.start(room=ctx.room, agent_session=session)

    # --- 6. Saludo proactivo con nombre del conductor ---
    if config.VOICE_PIPELINE == "pipeline":
        # Bypass de LLM: saltamos al TTS directo para ahorrar 1-2s de latencia inicial
        await session.say(
            f"Hola {nombre_conductor}. Soy el asistente de rastreo, ¿cómo va tu viaje y tienes alguna novedad?",
            add_to_chat_ctx=True
        )
    else:
        # Los modelos Realtime no soportan agent.say(), usan generate_reply()
        await session.generate_reply(
            instructions=(
                f"Saluda al conductor llamándolo por su nombre: {nombre_conductor}. "
                "Pregunta cómo va el viaje y si tiene alguna novedad."
            )
        )

    # --- 7. Esperar a que la llamada termine (conductor cuelga, agente llama end_call,
    #        o se alcanza el tiempo máximo de 8 minutos) ---
    try:
        await asyncio.wait_for(disconnect_event.wait(), timeout=480)
    except asyncio.TimeoutError:
        logger.warning("Tiempo máximo de llamada alcanzado (8 min). Cerrando forzosamente.")
        await ctx.room.disconnect()

    # --- 8. Extraer transcripción y enviar webhook de forma segura ---
    logger.info("Llamada finalizada. Extrayendo transcripción...")
    transcripcion = _extract_transcript(session)
    await WebhookService.send(
        webhook_url=config.WEBHOOK_URL,
        numero_viaje=numero_viaje,
        nombre_conductor=nombre_conductor,
        imei_gps=imei_gps,
        transcripcion=transcripcion,
    )


if __name__ == "__main__":
    agents.cli.run_app(server)
