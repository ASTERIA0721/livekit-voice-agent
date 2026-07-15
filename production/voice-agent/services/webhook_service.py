import asyncio
import logging
import aiohttp
import json
import os
from datetime import datetime

logger = logging.getLogger("webhook-service")


class WebhookService:
    """Envía la transcripción y datos del manifiesto a un webhook configurable o guarda en archivo."""

    @staticmethod
    async def send(
        webhook_url: str,
        numero_viaje: str,
        nombre_conductor: str,
        imei_gps: str,
        transcripcion: str,
    ) -> None:
        """Hace POST al webhook con los datos de la llamada finalizada, o guarda en disco si no hay URL."""
        payload = {
            "numero_viaje": numero_viaje,
            "nombre_conductor": nombre_conductor,
            "imei_gps": imei_gps,
            "transcripcion": transcripcion,
        }

        if not webhook_url:
            os.makedirs("transcripts", exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"transcripts/{numero_viaje}_{timestamp}.json"
            
            try:
                # Se guarda usando un thread para no bloquear el loop asíncrono
                await asyncio.to_thread(
                    WebhookService._save_to_file, filename, payload
                )
                logger.info(f"WEBHOOK_URL vacío. Transcripción guardada localmente en: {filename}")
            except Exception as e:
                logger.error(f"Error al guardar transcripción localmente: {e}")
            return

        logger.info(f"Enviando transcripción al webhook: {webhook_url}")
        logger.info(f"  Viaje: {numero_viaje} | Conductor: {nombre_conductor} | IMEI: {imei_gps}")
        logger.info(f"  Transcripción ({len(transcripcion)} chars)")

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    webhook_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as response:
                    if response.status >= 200 and response.status < 300:
                        logger.info(f"Webhook enviado exitosamente. HTTP {response.status}")
                    else:
                        body = await response.text()
                        logger.error(
                            f"Webhook respondió con error HTTP {response.status}: {body[:200]}"
                        )
        except asyncio.TimeoutError:
            logger.error("Timeout al intentar enviar el webhook.")
        except Exception as e:
            logger.error(f"Error enviando webhook: {e}")

    @staticmethod
    def _save_to_file(filename: str, payload: dict):
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

