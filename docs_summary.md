# Resumen de Documentación Oficial de LiveKit Agents

Este documento centraliza los hallazgos clave extraídos directamente de las rutas de documentación oficial solicitadas. Sirve como base fundamental para la refactorización y optimización de latencia del agente.

## 1. Prebuilt Tools
- **[EndCallTool](https://docs.livekit.io/agents/prebuilt/tools/end-call-tool/):** Herramienta nativa (`from livekit.agents.beta.tools import EndCallTool`) que el LLM invoca para cerrar la sesión. Maneja automáticamente el cierre del Job, desconexión de participantes SIP (`delete_room=True`), y permite configurar un mensaje de despedida (`end_instructions`). **Reemplaza nuestra implementación manual**.
- **[send_dtmf_events](https://docs.livekit.io/agents/prebuilt/tools/send-dtmf-events/):** Permite al agente enviar tonos DTMF a la línea telefónica. Útil si el agente necesita navegar por un IVR externo.

## 2. Models & LiveKit Inference
- **[Models Overview](https://docs.livekit.io/agents/models/):** LiveKit promueve dos arquitecturas principales: 
  1. Pipeline clásico (STT -> LLM -> TTS).
  2. Modelos Realtime (Speech-to-Speech).
  El uso de **LiveKit Inference** (`livekit.agents.inference`) permite consumir modelos de Deepgram, Cartesia y OpenAI sin necesidad de manejar API keys separadas, optimizando el ruteo.

## 3. Realtime Models
- **[Realtime Overview](https://docs.livekit.io/agents/models/realtime/):** Instanciado vía `AgentSession(llm=openai.realtime.RealtimeModel())`.
  - *Ventaja principal:* Latencia extremadamente baja al omitir los pasos HTTP discretos de STT y TTS.
  - *Limitaciones clave documentadas:*
    - **No soportan el método `agent.say()` (Scripted Speech):** Debes usar `generate_reply(instructions=...)` obligatoriamente, lo cual hace que el saludo inicial no pueda ser texto duro (hardcoded) a menos que uses una instancia TTS separada (Half-cascade).
    - **Transcripción diferida:** No entregan transcripciones *interim* (en vivo palabra por palabra), la transcripción del usuario llega con retraso.
    - El VAD depende del modelo directamente.

## 4. Audio Customization & TTS Caching
- **[Audio Customization](https://docs.livekit.io/agents/multimodality/audio/customization/):** Directriz crítica para optimizar la latencia del saludo inicial o espera de herramientas.
  - **Caching TTS Responses:** Permite pre-sintetizar un audio (ej. el saludo) usando el TTS, guardarlo en caché (frames) y emitirlo instantáneamente con `session.say(text, audio=cached_frames)`. 
  - Evita el tiempo de TTFB (Time to First Byte) del LLM y el TTS durante inicios de llamada y ejecuciones de funciones (ej. audios de "Déjame revisar eso por ti...").

## 5. Text & Transcriptions
- **[Multimodality / Text](https://docs.livekit.io/agents/multimodality/text/):** 
  - Explica cómo el pipeline reenvía la transcripción al room mediante `lk.transcription`.
  - Permite deshabilitar la sincronización de texto/audio con `sync_transcription=False` para enviar el texto al cliente lo más rápido posible.

---

# Diagnóstico Validado con la Documentación

Basándome rígidamente en esta documentación, las demoras reportadas tienen causas arquitectónicas exactas:

### Demora de 20s (Inicio de la llamada SIP)
La documentación del Server API indica que al crear un participante SIP, LiveKit negocia la llamada. Al estar `lk.sip.create_sip_participant` en la misma función asíncrona de FastAPI, el endpoint HTTP no responde hasta que el proceso SIP (marcado, ringing) avanza. La petición REST de tu aplicación espera esos 20 segundos.

### Demora de 10s (Latencia del Agente)
Si estás en `VOICE_PIPELINE=pipeline` con `openai.STT`:
1. El agente usa un Pipeline Clásico.
2. `openai.STT` (Whisper API REST) **no es streaming**. Requiere que el usuario guarde silencio absoluto (~1s), LiveKit empaqueta el WAV, lo sube a la API REST de OpenAI (~2-4s), OpenAI LLM procesa (~1s) y OpenAI TTS responde (~2s). Suma: **~8 a 10 segundos matemáticos**.
*Solución según docs:* Pasar al modo `RealtimeModel` (como ya lo tienes programado), o cambiar el STT a uno de streaming (Deepgram) vía LiveKit Inference.

---

## 6. Otras Referencias Relevantes
- **[Background Audio](https://docs.livekit.io/agents/multimodality/audio/background-audio/):** Manejo de reproducción simultánea (como sonido de fondo, tonos, o sonidos de "pensando"). Ayuda a evitar colisiones de audio.
- **[Custom Voices](https://docs.livekit.io/agents/multimodality/audio/custom-voices/):** Uso de voces clonadas en Inferencia de LiveKit. Útil para futuras iteraciones si se desea una voz corporativa específica.
