# LiveKit Voice Agent — Sistema de Rastreo de Conductores

Agente de voz basado en LiveKit que realiza llamadas automáticas a conductores, pregunta sobre el estado del viaje y envía la transcripción completa a un webhook al finalizar.

## Arquitectura

```
                       ┌─────────────────────────────────────────┐
POST /make_call        │          VPS 82.25.93.102                │
{numero_viaje,    ───► │  call-api → LiveKit SIP → Teléfono       │
 nombre_conductor,     │                  ↕                       │
 imei_gps,             │          Voice Agent (IA)                │
 celular}              │   Conversa sobre viaje y novedades       │
                       └────────────────┬────────────────────────┘
                                        │ Al colgar
                                        ▼
                              POST {transcripcion,
                                    numero_viaje,
                                    nombre_conductor,
                                    imei_gps}
                                    al WEBHOOK_URL
```

## Estructura del proyecto

```
livekit/
├── production/               # ← Código activo (VPS 82.25.93.102)
│   ├── infra/                # Docker Compose + configs servidor
│   │   ├── docker-compose.yml
│   │   ├── livekit.yaml
│   │   ├── sip-config.yaml
│   │   ├── .env.example
│   │   └── deploy.sh
│   │
│   ├── voice-agent/          # Agente de voz
│   │   ├── agent.py          # Lógica principal: manifiesto + webhook
│   │   ├── config.py
│   │   ├── prompts.py
│   │   ├── services/
│   │   │   └── webhook_service.py  # Envía POST al webhook al colgar
│   │   ├── tests/
│   │   │   └── test_webhook_service.py
│   │   └── Dockerfile
│   │
│   └── call-api/             # API para llamadas salientes
│       ├── api.py            # POST /make_call con manifiesto
│       ├── tests/
│       │   └── test_api.py
│       └── Dockerfile
│
└── legacy/                   # Código local/desarrollo (sin modificar)
    ├── sip/
    ├── voice-agent/
    └── call-api/
```

## Flujo completo

1. **Tu sistema** consulta la BD y hace `POST /make_call` con el manifiesto
2. **Call API** crea el room de LiveKit con el manifiesto como metadata y lanza la llamada SIP
3. **Voice Agent** se conecta al room, lee el manifiesto y llama al conductor
4. **Conversación**: el agente pregunta dónde va, cómo está el viaje, si hay novedades
5. **Al colgar**: el agente extrae la transcripción completa y hace `POST` al webhook:
   ```json
   {
     "numero_viaje": "VJ-001",
     "nombre_conductor": "Carlos López",
     "imei_gps": "123456789012345",
     "transcripcion": "Agente: Hola Carlos...\nConductor: Hola, todo bien..."
   }
   ```
6. **Tu sistema** recibe el webhook, guarda en BD y registra el reporte

## Puesta en marcha

> 📖 **Guía completa paso a paso (incluye Twilio y Netelip):**
> [`production/SETUP.md`](production/SETUP.md)

La guía cubre:
- Obtener y configurar credenciales de **Twilio** o **Netelip**
- Autorizar la IP de la VPS en el proveedor SIP
- Registrar el trunk con la CLI de LiveKit (`lk sip outbound create`)
- Preparar el `.env` local (el deploy lo sube al servidor)
- Ejecutar `check.sh` y `deploy.sh`, y verificar que todo funciona

### Resumen (ya con todo configurado)

```bash
# 1. Preparar el .env local (solo la primera vez)
cp production/infra/.env.example production/infra/.env
#    edita production/infra/.env con tus valores reales

# 2. Verificar que todo esté listo antes de subir
bash production/infra/check.sh

# 3. Deploy: sube el .env y arranca todo (interactivo o por parámetros)
bash production/infra/deploy.sh -h <IP_DEL_VPS> -u root -i ~/.ssh/id_ed25519

# 4. Test de llamada
curl -X POST http://<IP_DEL_VPS>:8095/make_call \
  -H "Content-Type: application/json" \
  -d '{
    "phone_number": "+573023262698",
    "numero_viaje": "VJ-001",
    "nombre_conductor": "Carlos López",
    "imei_gps": "123456789012345"
  }'
```

Respuesta:
```json
{
  "room_name": "tracking-VJ-001-a1b2c3",
  "sip_participant_id": "phone-+573023262698"
}
```

## Configuración

| Variable | Descripción | Requerido |
|----------|-------------|-----------|
| `OPENAI_API_KEY` | API Key de OpenAI | ✅ |
| `WEBHOOK_URL` | URL donde se envía POST con transcripción al colgar | ✅ |
| `SIP_OUTBOUND_TRUNK_ID` | ID del trunk SIP saliente en LiveKit | ✅ |
| `VOICE_PIPELINE` | `pipeline` (económico) o `realtime` (baja latencia) | Opcional |

### Voice Pipeline

| Pipeline | Latencia | Costo (~3 min) | Descripción |
|----------|----------|----------------|-------------|
| `pipeline` | Media | ~$0.07 | STT + LLM + TTS separados |
| `realtime` | Baja | ~$0.90 | OpenAI Realtime API |

## Ejecutar tests

```bash
# Tests del webhook service
cd production/voice-agent
pip install pytest pytest-asyncio aiohttp
pytest tests/test_webhook_service.py -v

# Tests de la call API
cd production/call-api
pip install pytest httpx fastapi
pytest tests/test_api.py -v
```

## Infraestructura VPS

| Servicio | Puerto | Descripción |
|----------|--------|-------------|
| LiveKit Server | 7880 | WebSocket + WebRTC |
| LiveKit SIP | 5060 | Troncal SIP |
| Call API | 8095 | `POST /make_call` |
| Redis | interno | Estado LiveKit |

## Legacy (desarrollo local)

El código anterior está en `legacy/`. Permite usar el playground de LiveKit para pruebas locales:

```bash
cd legacy/sip
docker compose up          # Levanta server local

cd legacy/voice-agent
./start-agent.bat          # Arranca agent en modo dev
# Conectar en: https://agents-playground.livekit.io (ws://localhost:7880)
```
