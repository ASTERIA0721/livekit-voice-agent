"""
Tests para la Call API.
Ejecutar: pytest tests/test_api.py -v
"""
import json
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient

import os
os.environ.setdefault("LIVEKIT_URL", "ws://localhost:7880")
os.environ.setdefault("LIVEKIT_API_KEY", "devkey")
os.environ.setdefault("LIVEKIT_API_SECRET", "secret")
os.environ.setdefault("SIP_OUTBOUND_TRUNK_ID", "ST_test")

from api import app

client = TestClient(app)


def test_health():
    """El endpoint /health debe responder 200."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@patch("api.api.LiveKitAPI")
def test_make_call_success(mock_livekit_cls):
    """POST /make_call con manifiesto completo debe iniciar la llamada correctamente."""
    mock_lk = AsyncMock()
    mock_livekit_cls.return_value = mock_lk

    # Mock create_room
    mock_lk.room.create_room = AsyncMock(return_value=MagicMock())

    # Mock create_sip_participant
    mock_participant = MagicMock()
    mock_participant.participant_identity = "phone-+573023262698"
    mock_lk.sip.create_sip_participant = AsyncMock(return_value=mock_participant)
    mock_lk.aclose = AsyncMock()

    payload = {
        "phone_number": "+573023262698",
        "numero_viaje": "VJ-001",
        "nombre_conductor": "Carlos López",
        "imei_gps": "123456789012345",
    }

    response = client.post("/make_call", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert "room_name" in data
    assert "VJ-001" in data["room_name"]   # El room_name incluye el numero_viaje
    assert data["sip_participant_id"] == "phone-+573023262698"

    # Verificar que se creó el room con metadata correcta
    create_room_call = mock_lk.room.create_room.call_args
    room_request = create_room_call[0][0]
    metadata = json.loads(room_request.metadata)
    assert metadata["numero_viaje"] == "VJ-001"
    assert metadata["nombre_conductor"] == "Carlos López"
    assert metadata["imei_gps"] == "123456789012345"


def test_make_call_missing_trunk():
    """POST /make_call sin SIP_OUTBOUND_TRUNK_ID debe responder 500."""
    original = os.environ.pop("SIP_OUTBOUND_TRUNK_ID", None)
    try:
        payload = {
            "phone_number": "+573023262698",
            "numero_viaje": "VJ-002",
            "nombre_conductor": "Pedro",
            "imei_gps": "000",
        }
        response = client.post("/make_call", json=payload)
        assert response.status_code == 500
        assert "SIP_OUTBOUND_TRUNK_ID" in response.json()["detail"]
    finally:
        if original:
            os.environ["SIP_OUTBOUND_TRUNK_ID"] = original
