# Guía Completa de Puesta en Marcha

Sigue esta guía en orden. Al final podrás ejecutar `deploy.sh` y hacer llamadas reales.

---

## Paso 1: Requisitos previos

- VPS accesible con su IP pública (ej: `123.45.67.89`) con usuario `root`
- Tu PC con `bash` (WSL, Git Bash, Mac o Linux)
- [LiveKit CLI](https://docs.livekit.io/home/cli/cli-setup/) instalado en tu PC:
  ```bash
  # Mac/Linux
  curl -sSL https://get.livekit.io/cli | bash

  # Windows (PowerShell)
  winget install LiveKit.LiveKitCLI
  ```
- Una API Key de OpenAI → [platform.openai.com/api-keys](https://platform.openai.com/api-keys)

---

## Paso 2: Obtener la IP pública de la VPS

Anota la IP de tu VPS (referida aquí como `<IP_DEL_VPS>`). La usarás en varios lugares.

---

## Paso 3: Configurar el proveedor SIP

Elige **Twilio** o **Netelip**. Solo necesitas uno.

---

### Opción A — Twilio

#### 3A.1 Obtener credenciales SIP de Twilio

1. Entra a [console.twilio.com](https://console.twilio.com)
2. Ve a **Voice → SIP Trunking → Elastic SIP Trunks → Create**
3. Anota:
   - **Termination URI** → será tu `address` en el JSON (ej: `your-project.pstn.twilio.com`)
   - **Username** y **Password** (credenciales de autenticación del trunk)
4. Ve a **Phone Numbers → Active Numbers** y anota el número en formato E.164 (ej: `+1XXXXXXXXXX`)

#### 3A.2 Autorizar la IP de la VPS en Twilio

1. En el trunk de Twilio ve a **Origination → Add Origination URI**:
   ```
   sip:<IP_DEL_VPS>:5060
   ```
2. En **Access Control → IP Access Control List** agrega tu `<IP_DEL_VPS>`

#### 3A.3 Completar el JSON de Twilio

Edita `production/infra/sip_configs/outbound-trunk-twilio.json`:
```json
{
  "trunk": {
    "name": "Twilio Outbound Trunk",
    "address": "tu-empresa.pstn.twilio.com",
    "numbers": ["+1XXXXXXXXXX"],
    "authUsername": "tu_usuario_twilio",
    "authPassword": "tu_password_twilio"
  }
}
```

---

### Opción B — Netelip (América Latina)

En tu panel de Netelip puedes contratar dos tipos de servicios. Elige el que mejor se adapte a tus necesidades. Usaremos el servidor `sip-am.netelip.com` para optimizar la latencia en Latam.

#### Ruta 1: SIP Trunking (Recomendado)
**Ventaja:** Ideal para conectar servidores como LiveKit. Permite múltiples llamadas simultáneas y autenticación directa por IP (sin contraseñas).

1. En el panel de Netelip ve a **SIP Trunking**.
2. En la configuración del troncal, autoriza la IP de la VPS:
   ```
   <IP_DEL_VPS>
   ```
3. Edita `production/infra/sip_configs/outbound-trunk-netelip.json` (omite usuario y contraseña):
   ```json
   {
     "trunk": {
       "name": "Netelip Outbound Trunk (IP Auth)",
       "address": "sip-am.netelip.com",
       "numbers": ["+34XXXXXXXXX"]
     }
   }
   ```

#### Ruta 2: Línea SIP
**Ventaja:** Ideal para conectar una extensión simple. Usa autenticación clásica por usuario y contraseña.

1. En el panel de Netelip ve a **Línea SIP**.
2. Anota el "Usuario SIP" y la "Contraseña SIP" que te envíen al correo o veas en el Configurador de Dispositivos.
3. Edita `production/infra/sip_configs/outbound-trunk-netelip.json` e ingresa tus credenciales:
   ```json
   {
     "trunk": {
       "name": "Netelip Outbound Line (User Auth)",
       "address": "sip-am.netelip.com",
       "numbers": ["+34XXXXXXXXX"],
       "authUsername": "tu_usuario_netelip",
       "authPassword": "tu_password_netelip"
     }
   }
   ```

---

## Paso 4: Preparar el `.env` y desplegar

### 4.1 Crear el `.env` local

Copia la plantilla y complétala. **El deploy sube este archivo al servidor**, así que ya no se crea a mano por SSH:

```bash
cp production/infra/.env.example production/infra/.env
# Edita production/infra/.env con tu OPENAI_API_KEY y WEBHOOK_URL reales.
# Deja SIP_OUTBOUND_TRUNK_ID=PENDIENTE por ahora — se completa en el Paso 6.
```

### 4.2 Verificar que todo esté listo (check local)

```bash
bash production/infra/check.sh
```

Marca con `[X]` lo que falte (`.env`, trunks SIP, llave SSH) y con `[!]` los avisos. Corrige los `[X]` antes de continuar.

### 4.3 Desplegar

```bash
# Interactivo: pregunta host, usuario y llave SSH (Enter = valor por defecto)
bash production/infra/deploy.sh

# O todo por parámetros (no interactivo):
bash production/infra/deploy.sh -h <IP_DEL_VPS> -u root -i ~/.ssh/id_ed25519
```

El script:
1. Corre el check local (puedes continuar si solo hay avisos)
2. Instala Docker en el servidor si no lo tiene
3. Copia todos los archivos **y sube tu `.env` local**
4. Hace build y arranca los servicios

---

## Paso 5: Verificar los servicios

El `.env` ya se subió en el Paso 4 (desde `production/infra/.env`), así que no hace falta crearlo a mano en el servidor.

```bash
ssh -i ~/.ssh/id_ed25519 root@<IP_DEL_VPS>
cd ~/livekit-prod && docker compose ps   # todos deben estar "running"
```

---

## Paso 6: Registrar el trunk SIP en LiveKit

Esto se hace **una sola vez** (o cuando cambias de proveedor). Se hace desde tu PC apuntando a la VPS:

```bash
# Apuntar CLI a tu VPS
export LIVEKIT_URL=http://<IP_DEL_VPS>:7880
export LIVEKIT_API_KEY=devkey
export LIVEKIT_API_SECRET=secret

# Con Twilio:
lk sip outbound create production/infra/sip_configs/outbound-trunk-twilio.json

# Con Netelip:
lk sip outbound create production/infra/sip_configs/outbound-trunk-netelip.json
```

El comando devuelve algo como:
```
SIPTrunk created: ST_abc123xyz...
```

Copia ese `ST_abc123xyz...`, ponlo en tu `.env` **local** (`production/infra/.env`) y vuelve a desplegar:

```bash
# Edita production/infra/.env →  SIP_OUTBOUND_TRUNK_ID=ST_abc123xyz...
bash production/infra/deploy.sh -h <IP_DEL_VPS> -u root -i ~/.ssh/id_ed25519
```

> Alternativa rápida sin re-desplegar (editar directo en el servidor):
> ```bash
> ssh -i ~/.ssh/id_ed25519 root@<IP_DEL_VPS>
> sed -i 's/SIP_OUTBOUND_TRUNK_ID=.*/SIP_OUTBOUND_TRUNK_ID=ST_abc123xyz.../' ~/livekit-prod/.env
> cd ~/livekit-prod && docker compose restart call-api voice-agent
> ```

---

## Paso 7: Registrar la dispatch rule (para llamadas entrantes)

> **Nota importante:** Este proyecto está diseñado para realizar llamadas automáticas **salientes** a conductores. Este paso 7 es **completamente opcional** y solo debes realizarlo si necesitas que los conductores puedan devolver la llamada y que el agente les conteste. Si no, puedes omitirlo.

Solo si quieres recibir llamadas (no solo hacerlas):

```bash
lk sip inbound create production/infra/sip_configs/inbound-trunk.json
lk sip dispatch create production/infra/sip_configs/dispatch-rule.json
```

---

## Paso 8: Probar una llamada

```bash
curl -X POST http://<IP_DEL_VPS>:8095/make_call \
  -H "Content-Type: application/json" \
  -d '{
    "phone_number": "+573023262698",
    "numero_viaje": "VJ-001",
    "nombre_conductor": "Carlos López",
    "imei_gps": "123456789012345"
  }'
```

Respuesta esperada:
```json
{
  "room_name": "tracking-VJ-001-a1b2c3",
  "sip_participant_id": "phone-+573023262698"
}
```

Al contestar y colgar, el webhook recibe:
```json
{
  "numero_viaje": "VJ-001",
  "nombre_conductor": "Carlos López",
  "imei_gps": "123456789012345",
  "transcripcion": "Agente: Hola Carlos...\nConductor: Hola, todo bien..."
}
```

> **Tip:** Usa [https://webhook.site](https://webhook.site) como `WEBHOOK_URL` para ver el payload en tiempo real.

---

## Redeploy tras cambios en el código

```bash
# Desde tu PC
bash production/infra/deploy.sh -h <IP_DEL_VPS> -u root -i ~/.ssh/id_ed25519
```

No necesitas volver a registrar los trunks — el `ST_xxxx` persiste en tu `.env` local y se vuelve a subir.

---

## Checklist rápido

```
[ ] CLI de LiveKit instalada en tu PC
[ ] API Key de OpenAI obtenida
[ ] Cuenta Twilio o Netelip con troncal SIP creado
[ ] IP del VPS autorizada en el panel del proveedor SIP
[ ] JSON del trunk completado con credenciales reales
[ ] .env local creado (production/infra/.env) con OPENAI_API_KEY y WEBHOOK_URL
[ ] check.sh sin errores [X] (bash production/infra/check.sh)
[ ] deploy.sh ejecutado exitosamente (sube el .env y arranca los servicios)
[ ] docker compose ps → todos "running"
[ ] lk sip outbound create ejecutado → ST_xxxx anotado
[ ] SIP_OUTBOUND_TRUNK_ID puesto en .env local + redeploy
[ ] Llamada de prueba exitosa
[ ] Webhook recibido con transcripción
```
