"""
Tests para WebhookService.
Ejecutar: pytest tests/test_webhook_service.py -v
"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from services.webhook_service import WebhookService


@pytest.mark.asyncio
async def test_send_success():
    """WebhookService.send() hace POST con el payload correcto."""
    mock_response = MagicMock()
    mock_response.status = 200

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)
    mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_response)
    mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)

    with patch("services.webhook_service.aiohttp.ClientSession", return_value=mock_session):
        await WebhookService.send(
            webhook_url="https://webhook.test/endpoint",
            numero_viaje="VJ-001",
            nombre_conductor="Juan Pérez",
            imei_gps="123456789012345",
            transcripcion="Agente: Hola Juan.\nConductor: Hola, todo bien.",
        )

    mock_session.post.assert_called_once()
    call_kwargs = mock_session.post.call_args
    # Verificar URL
    assert call_kwargs[0][0] == "https://webhook.test/endpoint"
    # Verificar payload
    payload = call_kwargs[1]["json"]
    assert payload["numero_viaje"] == "VJ-001"
    assert payload["nombre_conductor"] == "Juan Pérez"
    assert payload["imei_gps"] == "123456789012345"
    assert "Juan" in payload["transcripcion"]


@pytest.mark.asyncio
async def test_send_skips_when_no_url():
    """WebhookService.send() no hace POST si WEBHOOK_URL está vacío."""
    with patch("services.webhook_service.aiohttp.ClientSession") as mock_session_cls:
        await WebhookService.send(
            webhook_url="",
            numero_viaje="VJ-002",
            nombre_conductor="Pedro",
            imei_gps="000",
            transcripcion="Agente: Hola.",
        )
    mock_session_cls.assert_not_called()


@pytest.mark.asyncio
async def test_send_handles_http_error():
    """WebhookService.send() no lanza excepción si el webhook responde con error HTTP."""
    mock_response = MagicMock()
    mock_response.status = 500
    mock_response.text = AsyncMock(return_value="Internal Server Error")

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)
    mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_response)
    mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)

    with patch("services.webhook_service.aiohttp.ClientSession", return_value=mock_session):
        # No debe lanzar excepción
        await WebhookService.send(
            webhook_url="https://webhook.test/fail",
            numero_viaje="VJ-003",
            nombre_conductor="Ana",
            imei_gps="111",
            transcripcion="Agente: Hola.",
        )
