import json
import logging
import uuid

from fastapi import FastAPI, HTTPException, BackgroundTasks
from livekit import api
from pydantic import BaseModel
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("call-api")

app = FastAPI(title="LiveKit Call API", version="2.0.0")


class CallRequest(BaseModel):
    phone_number: str          # E.164 — ej: "+573023262698"
    numero_viaje: str          # Número / identificador del viaje
    nombre_conductor: str      # Nombre completo del conductor
    imei_gps: str              # IMEI GPS del conductor


class CallResponse(BaseModel):
    room_name: str
    sip_participant_id: str


@app.post("/make_call", response_model=CallResponse)
async def make_call(req: CallRequest, background_tasks: BackgroundTasks):
    trunk_id = os.environ.get("SIP_OUTBOUND_TRUNK_ID")
    if not trunk_id:
        raise HTTPException(status_code=500, detail="SIP_OUTBOUND_TRUNK_ID no configurado")

    # Nombre del room único por llamada
    room_name = f"tracking-{req.numero_viaje}-{uuid.uuid4().hex[:6]}"
    participant_identity = f"phone-{req.phone_number}"

    # El manifiesto viaja como metadata del room — el agente lo lee al conectarse
    room_metadata = json.dumps({
        "numero_viaje": req.numero_viaje,
        "nombre_conductor": req.nombre_conductor,
        "imei_gps": req.imei_gps,
    })

    logger.info(
        f"Iniciando llamada (SIP Async) | Viaje: {req.numero_viaje} | "
        f"Conductor: {req.nombre_conductor} | Tel: {req.phone_number} | Room: {room_name}"
    )

    async def _start_sip_call():
        lk = api.LiveKitAPI(
            url=os.environ["LIVEKIT_URL"],
            api_key=os.environ["LIVEKIT_API_KEY"],
            api_secret=os.environ["LIVEKIT_API_SECRET"],
        )
        try:
            # Crear el room con el manifiesto en metadata
            await lk.room.create_room(
                api.CreateRoomRequest(
                    name=room_name,
                    metadata=room_metadata,
                )
            )

            # Llamar al conductor vía SIP
            await lk.sip.create_sip_participant(
                api.CreateSIPParticipantRequest(
                    sip_trunk_id=trunk_id,
                    sip_call_to=req.phone_number,
                    room_name=room_name,
                    participant_identity=participant_identity,
                    play_dialtone=True,
                )
            )
            logger.info(f"SIP Connect enviado: room={room_name}, participante={participant_identity}")
        except Exception as e:
            logger.error(f"Error iniciando llamada SIP en background para {req.phone_number}: {e}")
        finally:
            await lk.aclose()

    # Añadir a tareas en segundo plano
    background_tasks.add_task(_start_sip_call)

    return CallResponse(
        room_name=room_name,
        sip_participant_id=participant_identity,
    )


@app.get("/health")
async def health():
    return {"status": "ok"}
