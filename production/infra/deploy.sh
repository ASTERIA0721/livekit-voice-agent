#!/bin/bash
# =============================================================================
# Deploy LiveKit Voice Agent a un servidor
# Uso:
#   bash production/infra/deploy.sh                          # interactivo (pregunta todo)
#   bash production/infra/deploy.sh -h 172.24.1.20           # host por flag, resto por default
#   bash production/infra/deploy.sh -h 172.24.1.20 -u root -i ~/.ssh/id_ed25519
#   bash production/infra/deploy.sh 172.24.1.20              # IP posicional (compatibilidad)
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AGENT_DIR="$SCRIPT_DIR/../voice-agent"
API_DIR="$SCRIPT_DIR/../call-api"

# --- Defaults ---
VPS_IP=""
VPS_USER="root"
SSH_KEY="$HOME/.ssh/id_ed25519"
REMOTE_DIR="~/livekit-prod"

# --- Flags (acepta también la IP como argumento posicional) ---
_host_set=0; _user_set=0; _key_set=0
while [ $# -gt 0 ]; do
    case "$1" in
        -h|--host) VPS_IP="$2";   _host_set=1; shift 2;;
        -u|--user) VPS_USER="$2"; _user_set=1; shift 2;;
        -i|--key)  SSH_KEY="$2";  _key_set=1;  shift 2;;
        --help)
            echo "Uso: bash $0 [-h HOST] [-u USUARIO] [-i LLAVE_SSH]"
            exit 0;;
        -*) echo "Opción desconocida: $1"; exit 1;;
        *)  VPS_IP="$1"; _host_set=1; shift;;
    esac
done

# --- Modo interactivo: pedir solo lo que NO vino por flag (Enter = valor por defecto) ---
if [ "$_host_set" -eq 0 ]; then
    read -p "IP/host del servidor: " VPS_IP
fi
if [ "$_user_set" -eq 0 ]; then
    read -p "Usuario SSH [$VPS_USER]: " _in_user
    VPS_USER="${_in_user:-$VPS_USER}"
fi
if [ "$_key_set" -eq 0 ]; then
    read -p "Llave SSH [$SSH_KEY]: " _in_key
    SSH_KEY="${_in_key:-$SSH_KEY}"
fi

# Expandir ~ en la ruta de la llave (bash no lo hace dentro de variables)
SSH_KEY="${SSH_KEY/#\~/$HOME}"

# --- Validaciones ---
if [ -z "$VPS_IP" ]; then
    echo "Error: falta la IP/host del servidor."
    exit 1
fi
if [ ! -f "$SSH_KEY" ]; then
    echo "Error: no se encontró la llave SSH: $SSH_KEY"
    echo "Genera una con 'ssh-keygen -t ed25519' o indica otra con -i <ruta>."
    exit 1
fi

SSH_CMD="ssh -o StrictHostKeyChecking=accept-new -i $SSH_KEY $VPS_USER@$VPS_IP"
SCP_CMD="scp -o StrictHostKeyChecking=accept-new -i $SSH_KEY"

echo "=== Deploy LiveKit Voice Agent → $VPS_USER@$VPS_IP (llave: $SSH_KEY) ==="

# 1: Check local previo
echo "[1/7] Verificando configuración local..."
if ! bash "$SCRIPT_DIR/check.sh" "$SSH_KEY"; then
    echo ""
    read -p "El check reportó problemas. ¿Continuar de todos modos? [y/N]: " _cont
    case "$_cont" in
        y|Y|s|S) echo "Continuando...";;
        *) echo "Abortado."; exit 1;;
    esac
fi

# 2: Instalar Docker si no hay
echo "[2/7] Verificando Docker..."
$SSH_CMD <<'ENDSSH'
if ! command -v docker &>/dev/null; then
    echo "Instalando Docker..."
    curl -fsSL https://get.docker.com | sh
    echo "Docker instalado."
else
    echo "Docker OK: $(docker --version)"
fi
ENDSSH

# 3: Crear directorios remotos
echo "[3/7] Creando directorios remotos..."
$SSH_CMD "mkdir -p $REMOTE_DIR/voice-agent/services $REMOTE_DIR/call-api"

# 4: Copiar archivos de infraestructura (+ .env local si existe)
echo "[4/7] Copiando infra (docker-compose, configs)..."
$SCP_CMD "$SCRIPT_DIR/docker-compose.yml"  "$VPS_USER@$VPS_IP:$REMOTE_DIR/docker-compose.yml"
$SCP_CMD "$SCRIPT_DIR/livekit.yaml"        "$VPS_USER@$VPS_IP:$REMOTE_DIR/"
$SCP_CMD "$SCRIPT_DIR/sip-config.yaml"     "$VPS_USER@$VPS_IP:$REMOTE_DIR/"
if [ -f "$SCRIPT_DIR/.env" ]; then
    echo "      Subiendo .env local → $REMOTE_DIR/.env"
    $SCP_CMD "$SCRIPT_DIR/.env"            "$VPS_USER@$VPS_IP:$REMOTE_DIR/.env"
fi

# 5: Copiar voice-agent
echo "[5/7] Copiando voice-agent..."
$SCP_CMD "$AGENT_DIR/Dockerfile"               "$VPS_USER@$VPS_IP:$REMOTE_DIR/voice-agent/"
$SCP_CMD "$AGENT_DIR/entrypoint.sh"            "$VPS_USER@$VPS_IP:$REMOTE_DIR/voice-agent/"
$SCP_CMD "$AGENT_DIR/agent.py"                 "$VPS_USER@$VPS_IP:$REMOTE_DIR/voice-agent/"
$SCP_CMD "$AGENT_DIR/config.py"                "$VPS_USER@$VPS_IP:$REMOTE_DIR/voice-agent/"
$SCP_CMD "$AGENT_DIR/prompts.py"               "$VPS_USER@$VPS_IP:$REMOTE_DIR/voice-agent/"
$SCP_CMD "$AGENT_DIR/requirements.txt"         "$VPS_USER@$VPS_IP:$REMOTE_DIR/voice-agent/"
$SCP_CMD "$AGENT_DIR/services/__init__.py"     "$VPS_USER@$VPS_IP:$REMOTE_DIR/voice-agent/services/"
$SCP_CMD "$AGENT_DIR/services/webhook_service.py" "$VPS_USER@$VPS_IP:$REMOTE_DIR/voice-agent/services/"

# 6: Copiar call-api
echo "[6/7] Copiando call-api..."
$SCP_CMD "$API_DIR/Dockerfile"        "$VPS_USER@$VPS_IP:$REMOTE_DIR/call-api/"
$SCP_CMD "$API_DIR/api.py"            "$VPS_USER@$VPS_IP:$REMOTE_DIR/call-api/"
$SCP_CMD "$API_DIR/requirements.txt"  "$VPS_USER@$VPS_IP:$REMOTE_DIR/call-api/"

# 7: Build y arrancar
echo "[7/7] Build y arranque de servicios..."
$SSH_CMD <<ENDSSH
cd $REMOTE_DIR

if [ ! -f .env ]; then
    echo ""
    echo "⚠  No se encontró .env en $REMOTE_DIR/.env"
    echo "Crea el archivo con:"
    echo "  cat > $REMOTE_DIR/.env << 'EOF'"
    echo "  OPENAI_API_KEY=sk-xxxx..."
    echo "  VOICE_PIPELINE=pipeline"
    echo "  WEBHOOK_URL=https://tu-webhook.com/endpoint"
    echo "  SIP_OUTBOUND_TRUNK_ID=ST_xxxx..."
    echo "  EOF"
    echo ""
    echo "Luego ejecuta: cd $REMOTE_DIR && docker compose up -d"
    exit 1
fi

docker compose down 2>/dev/null || true
docker compose build voice-agent call-api
docker compose up -d

echo ""
echo "=== Estado de servicios ==="
docker compose ps
ENDSSH

echo ""
echo "=== Deploy completo ==="
echo "  LiveKit Server : ws://$VPS_IP:7880"
echo "  SIP endpoint   : sip:$VPS_IP:5060"
echo "  Call API       : http://$VPS_IP:8095"
echo ""
echo "Test llamada saliente:"
echo "  curl -X POST http://$VPS_IP:8095/make_call \\"
echo "    -H 'Content-Type: application/json' \\"
echo "    -d '{\"phone_number\":\"+573023262698\",\"numero_viaje\":\"VJ-001\",\"nombre_conductor\":\"Juan\",\"imei_gps\":\"123456789\"}'"
echo ""
echo "Logs: ssh -i $SSH_KEY $VPS_USER@$VPS_IP 'cd $REMOTE_DIR && docker compose logs -f'"
