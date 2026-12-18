# Pruebas de carga y disponibilidad (JMeter)

Usa `POST /api/v1/encomiendas/pre-registro` en una base de pruebas. Cada solicitud válida crea un pre-registro.

- `carmencita_preregistro.jmx` ejecuta dos escenarios en orden: disponibilidad y carga concurrente.
- `preregistro_data.csv` contiene los DNI y destinos de prueba que comparten los hilos.

Ambos escenarios esperan el código HTTP 201. El primero también comprueba que cada respuesta llegue dentro del plazo que indica `sla_ms`.

## Requisitos
- Apache JMeter 5.6+ (`https://jmeter.apache.org/download_jmeter.cgi`), requiere Java 8+.
- API de pruebas en tu equipo o en Cloud Run.

## Ejecución desde la terminal

Consulta `GET /api/v1/encomiendas/aviso-privacidad` en la API de pruebas y revisa el aviso. El plan simula su aceptación con datos ficticios. Sustituye el valor de `VERSION` por el campo `version` de esa respuesta.

```bash
# Desde tests/carga/ en Bash
VERSION=2026-10-11
# Primero 10 envíos con un hilo. Después, 50 hilos durante 120 segundos.
jmeter -n -t carmencita_preregistro.jmx -l resultados_carga.jtl \
  -Jprivacy_version="$VERSION" \
  -Jhost=127.0.0.1 -Jport=8000 -Jthreads=50 -Jrampup=30 -Jduration=120

# Genera el informe HTML.
jmeter -g resultados_carga.jtl -o reporte_html/
```

En Cloud Run, usa el dominio del servicio de pruebas en `-Jhost`, con `-Jprotocol=https` y `-Jport=443`. Si recibes un código 422, verifica la versión del aviso y los datos del CSV.

## Parámetros (`-J`)
| Propiedad | Valor inicial | Descripción |
|---|---|---|
| `privacy_version` | Sin valor | Versión vigente del aviso de privacidad |
| `host` / `port` / `protocol` | `127.0.0.1` / `8000` / `http` | Destino |
| `threads` | `50` | Hilos concurrentes (escenario de carga) |
| `rampup` | `30` | Segundos para arrancar todos los hilos |
| `duration` | `120` | Duración del escenario de carga (s) |
| `sla_ms` | `2000` | Umbral de tiempo de respuesta del smoke (Duration Assertion) |
| `smoke_loops` | `10` | Nº de envíos del escenario de disponibilidad |
