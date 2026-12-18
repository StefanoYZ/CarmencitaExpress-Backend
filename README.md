# CarmencitaExpress Backend

API de Carmencita Express. La aplicación web consulta los servicios de este repositorio mediante HTTP.

## Tecnologías y servicios

- Python 3.11
- FastAPI
- Pydantic / pydantic-settings
- SQLAlchemy 2 + PostgreSQL
- Autenticación con JWT y control de acceso por roles y permisos
- Lycet/Greenter para la integración con SUNAT beta
- Mercado Pago / Yape para pagos
- RENIEC como API externa
- Docker (`Dockerfile` en la raíz)
- Google Cloud Run, Cloud SQL, Artifact Registry y Secret Manager

El despliegue continuo usa GitHub Actions con Workload Identity Federation, sin
claves JSON de cuentas de servicio.

## Módulos

Busca la lógica de cada servicio en `app/modules`:

- `app/modules/clients`
- `app/modules/shipments`
- `app/modules/quotes`
- `app/modules/sunat`
- `app/modules/reniec`
- `app/modules/payments`
- `app/modules/yape`
- `app/modules/optimization_poc` (estiba con Worst Fit)
- `app/modules/asistente` (CarmiBot)
- `app/modules/claims` (reclamos)
- `app/modules/agencies` (agencias)

La web y Postman usan estas rutas en español:

- `/api/v1/clientes`
- `/api/v1/encomiendas`
- `/api/v1/cotizaciones`
- `/api/v1/sunat`

## Variables de entorno

```env
APP_NAME=Carmencita Smart System
API_PREFIX=/api/v1
DATABASE_URL=postgresql+psycopg2://postgres:password@localhost:5432/carmencita_db
AUTO_CREATE_SCHEMA=true
DB_POOL_SIZE=2
DB_MAX_OVERFLOW=0
SUNAT_ENV=mock
SUNAT_PROVIDER=lycet
SUNAT_ALLOW_REAL_EMISSION=false
LYCET_API_URL=http://localhost:8001
LYCET_CLIENT_TOKEN=your_lycet_token

RENIEC_API_URL=https://api-reniec.example.com
RENIEC_API_TOKEN=your_reniec_token

MERCADOPAGO_PUBLIC_KEY=your_mercadopago_public_key
MERCADOPAGO_ACCESS_TOKEN=your_mercadopago_access_token
```

Guarda las credenciales en `.env` para el desarrollo local. Excluye del repositorio ese archivo, los certificados y los tokens de acceso.

En Cloud Run, configura `DB_USER`, `DB_PASSWORD`, `DB_NAME` e `INSTANCE_UNIX_SOCKET`
en lugar de `DATABASE_URL`. Así puedes usar contraseñas con caracteres reservados
sin codificarlas como URL. `DB_PASSWORD`, `SECRET_KEY` y
`DEFAULT_ADMIN_PASSWORD` provienen de Secret Manager.

## Ejecución local

Crea la base de datos en PostgreSQL:

```sql
CREATE DATABASE carmencita_db;
```

En desarrollo, `AUTO_CREATE_SCHEMA=true` crea las tablas y los datos iniciales
al arrancar la API. En Cloud Run, el flujo de despliegue ejecuta `python -m app.db_bootstrap`
antes de iniciar el servicio con `AUTO_CREATE_SCHEMA=false`.

```powershell
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Si el puerto `8000` está ocupado, usa otro y actualiza `VITE_API_BASE_URL` en la web:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8002
```

Comprobaciones locales:

- Estado de la API: `GET http://127.0.0.1:8000/health`
- Conexión a PostgreSQL: `GET http://127.0.0.1:8000/ready`
- Documentación interactiva: `http://127.0.0.1:8000/docs`

## Despliegue en Google Cloud

Sigue los pasos de PowerShell en [`deploy/README.md`](deploy/README.md). La configuración predeterminada usa
`southamerica-west1`, escala Cloud Run de cero a una instancia y mantiene SUNAT
en modo `mock`. Cloud SQL consume crédito promocional mientras quede saldo y
puede generar cargos al agotarse; revisa el presupuesto antes de crearlo.

## Rutas principales

Para iniciar sesión, envía tus credenciales a `POST /api/v1/auth/login`. En las rutas internas, incluye `Authorization: Bearer <access_token>` y usa una cuenta con acceso a la agencia.

En el registro público, consulta el aviso de privacidad antes de enviar los datos. Tras la aceptación, incluye `aviso_privacidad_aceptado: true` y copia `version` en `version_aviso_privacidad`. Para confirmar un pre-registro pagado, envía `X-Registration-Token` y `X-Document-Token`. Para descargar la etiqueta o la boleta pública, usa el segundo token.

General:
- `GET /health`
- `GET /ready`
- `GET /`

Clientes:
- `POST /api/v1/clientes`
- `GET /api/v1/clientes`
- `GET /api/v1/clientes/{dni}`

Encomiendas:
- `GET /api/v1/encomiendas/aviso-privacidad`
- `POST /api/v1/encomiendas/pre-registro`
- `POST /api/v1/encomiendas/registro-publico`
- `POST /api/v1/encomiendas/{id}/confirmar-publico`
- `POST /api/v1/encomiendas/{id}/documentos/{tipo}/pdf`
- `POST /api/v1/encomiendas`
- `GET /api/v1/encomiendas`
- `GET /api/v1/encomiendas/{encomienda_id}`
- `GET /api/v1/encomiendas/codigo/{codigo_encomienda}`
- `PUT /api/v1/encomiendas/{encomienda_id}`
- `DELETE /api/v1/encomiendas/{encomienda_id}`

Cotizaciones:
- `POST /api/v1/cotizaciones/calcular`

SUNAT:
- `POST /api/v1/sunat/boletas/emitir-desde-encomienda`
- `GET /api/v1/sunat/boletas/mock/{serie}/{numero}/pdf`
- `POST /api/v1/sunat/boletas/beta/pdf-desde-encomienda`
- `POST /api/v1/sunat/boletas/beta/xml-desde-encomienda`

RENIEC:
- `GET /api/v1/reniec/{dni}`

Pagos:
- `GET /api/v1/payments/public-key`
- `POST /api/v1/payments/process-payment`
- `POST /api/v1/yape/process-payment`

Cuando desactivas la integración con Mercado Pago, las respuestas de pago simulado incluyen `X-Payment-Simulated: true`. Una aprobación de prueba no representa un cobro. El modo de SUNAT controla los comprobantes por separado.

Estiba:
- `GET /api/v1/optimization/poc/scenario`
- `POST /api/v1/optimization/poc/worst-fit/run`

## Boletas simuladas

Configura `SUNAT_ENV=mock` y usa una cuenta de prueba con permisos de registro y emisión.

1. Registra una encomienda desde una agencia activa.
2. Calcula la cotización y confirma el pago de prueba.
3. Solicita la boleta desde la encomienda y descarga el PDF.

Ejemplo de registro interno con datos ficticios:

```json
{
  "remitente_tipo_documento": "DNI",
  "remitente_numero_documento": "12345678",
  "remitente_nombre": "Juan Pérez López",
  "remitente_direccion": "Trujillo",
  "remitente_telefono": "987654321",
  "destinatario_tipo_documento": "DNI",
  "destinatario_numero_documento": "87654321",
  "destinatario_nombre": "María López",
  "destinatario_direccion": "Angasmarca",
  "destinatario_telefono": "988888888",
  "origen": "Trujillo",
  "destino": "Angasmarca",
  "descripcion": "Caja con ropa",
  "tipo_contenido": "ROPA",
  "orientacion_base": "LARGO_ANCHO",
  "peso_kg": 3.5,
  "largo_cm": 40,
  "ancho_cm": 30,
  "alto_cm": 25,
  "fragilidad": "MEDIA"
}
```

Para cotizar, reemplaza `1` por el identificador de la encomienda:

```json
{
  "encomienda_id": 1
}
```

Para emitir la boleta simulada, usa el mismo identificador:

```json
{
  "encomienda_id": 1,
  "confirmar_pago": true
}
```

En modo `mock`, la API genera boletas locales sin valor tributario y no contacta con SUNAT ni con Lycet. Usa el campo `pdf_url` de la respuesta para descargar el PDF con el permiso `sunat.download_pdf`.

## Pruebas con SUNAT beta

Configura `SUNAT_ENV=beta`, activa la integración con Lycet en **Desarrollo** e inicia Lycet en `http://localhost:8001`. Usa una encomienda nueva: si ya tiene boleta, la API devuelve el comprobante anterior.

Envía el identificador de la encomienda. La API prepara los datos tributarios y añade el token al consultar Lycet.

Endpoints beta:

```text
POST /api/v1/sunat/boletas/beta/pdf-desde-encomienda
POST /api/v1/sunat/boletas/beta/xml-desde-encomienda
POST /api/v1/sunat/boletas/emitir-desde-encomienda
```

Cuerpo de la solicitud:

```json
{
  "encomienda_id": 1,
  "confirmar_pago": true
}
```

Rutas internas de Lycet con un token de ejemplo:

```text
POST http://localhost:8001/api/v1/invoice/pdf?token=123456
POST http://localhost:8001/api/v1/invoice/xml?token=123456
POST http://localhost:8001/api/v1/invoice/send?token=123456
```

El código `cdrResponse.code = "0"` puede indicar que SUNAT aceptó la prueba. El comprobante beta no tiene valor tributario.
