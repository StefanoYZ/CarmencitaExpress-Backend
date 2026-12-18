# CLAUDE.md

@AGENTS.md

## Repositories

This project is split across two repos:
- **Backend** (`CarmencitaExpress-Backend/`): FastAPI and PostgreSQL
- **Frontend** (`Front-Carmencita/frontend/`) — React 18 + Vite + Tailwind CSS

---

## Backend

### Run commands

```bash
# Start the API from the backend repository root
uvicorn app.main:app --reload

# Run all tests
pytest

# Run a single test file
pytest app/tests/test_public_documents.py

# Run with coverage
pytest --cov=app
```

API docs available at `http://127.0.0.1:8000/docs` when running.

### Architecture

- `app/main.py` — FastAPI app, CORS middleware, router registration, startup hooks
- `app/core/config.py` — `Settings` via pydantic-settings (reads `.env`); normalizes `postgres://` → `postgresql+psycopg2://`
- `app/core/database.py` — SQLAlchemy engine/session, `create_db_tables()`, `sync_development_schema()`
- `app/core/dependencies.py` — `get_current_user()`, `require_permission(code)`, `require_role(name)`
- `app/core/security.py` — JWT HS256 encode/decode, PBKDF2-SHA256 password hashing
- `app/core/business_time.py` — `business_now()` returns current time in `America/Lima`

Use `/api/v1` for module routes. The service exposes `/`, `/health` and `/ready` at the root.

### Module pattern

Look in `app/modules/<name>/` for these files, where applicable:
- `model.py` — SQLAlchemy ORM model (adds to `Base.metadata`)
- `schema.py` — Pydantic v2 schemas for request/response
- `service.py` — Business logic, calls repository
- `router.py` — FastAPI router, declares endpoints, uses `require_permission`/`require_role` dependencies
- `repository.py` — DB queries (receives `Session`)

### Database

- With `AUTO_CREATE_SCHEMA=true`, the API runs these steps at startup. On Cloud Run, run `python -m app.db_bootstrap` before starting the service:
  1. `Base.metadata.create_all()` — creates missing tables
  2. `sync_development_schema()` — adds missing columns to existing tables using raw `ALTER TABLE`
- **Never add Alembic migrations.** Follow the existing pattern instead.
- `seed_initial_access_control(db)` seeds roles, permissions, role-permission assignments, and the default admin user (idempotent).
- `seed_default_destinations(db)` seeds route destinations (idempotent).

### Auth & roles

Built-in roles: `ADMIN_GENERAL`, `AGENCY_ADMIN`, `SECRETARIA`, `ESTIBA`, `DEVELOPER`.

Check the role, permission and agency scope for each operation:
- `require_permission("encomiendas.write")` — checks the decoded JWT user's permission codes
- `require_role("SECRETARIA")` — role check (use sparingly; prefer permissions)
- `hasAnyPermission` grants `ADMIN_GENERAL` access to permission checks on the frontend. Strict role guards still apply.

For public registration, read `GET /api/v1/encomiendas/aviso-privacidad` first. Include the accepted version in the request. Paid registrations and document downloads require `X-Document-Token`. To confirm a pre-registration, also send `X-Registration-Token`.

### Business logic

**Tariff formula:**
```
price = base_rate(route) + peso_kg×2 + volume_m3×20 + fragility_surcharge
fragility_surcharge: BAJA=0, MEDIA=5, ALTA=10
price_with_igv = price × 1.18
```

**Shipments:** See `app/modules/shipments/constants.py` for status codes. Keep pre-registration, payment confirmation and document access separate. Use Worst Fit for load planning.

**Receipts:** `issue_receipt_from_shipment` reuses an existing receipt. For new receipts it calls Lycet only when the integration is enabled and `SUNAT_ENV=beta`. Otherwise it generates a local mock. Keep the environment visible in summaries and PDFs.

### Key env vars (see `.env.example`)

```
DATABASE_URL
SECRET_KEY
SUNAT_ENV
LYCET_API_URL
RENIEC_API_URL
MERCADOPAGO_ACCESS_TOKEN
```

### Measurement logs module

See `app/modules/measurement_logs/` for performance logs, including:
- `logs_emision_boleta` — timing for boleta emission; FK to `encomiendas` and `boletas_electronicas`
- `logs_servicio_transporte` — timing for registro/carga/entrega phases; FK to `encomiendas`

---

## Frontend

### Run commands

```bash
# From Front-Carmencita/frontend/
npm run dev        # dev server
npm run build      # production build
npm run lint       # ESLint
npm run test       # Vitest (run once)
npm run test:watch # Vitest watch mode
npm run test:e2e   # Playwright
```

### Architecture

- `src/main.jsx` — React root, wraps in `<AuthProvider>` + `<BrowserRouter>`
- `src/routes/AppRoutes.jsx` — all route definitions; uses `ProtectedRoute` with role/permission guards
- `src/context/AuthContext.jsx` holds JWT state. `src/auth/accessControl.js` defines role and permission helpers.
- `src/services/apiClient.js` — Axios instance; injects `Authorization: Bearer <token>`; dispatches `carmencita:auth-expired` custom event on 401
- `src/services/` — one file per domain (`encomiendasService.js`, `sunatService.js`, etc.)

API base URL is read from `VITE_API_BASE_URL` env var (defaults to `/api/v1`).

### Key pages

| Route | Component | Role required |
|---|---|---|
| `/secretaria` | `SecretariaDashboard` | SECRETARIA |
| `/admin/agencias` | `Agencias` | ADMIN_GENERAL |
| `/admin/agencias/mia` | `MyAgencyRedirect` | AGENCY_ADMIN |
| `/admin/developer` | `DeveloperView` | DEVELOPER |
| `/admin/optimizacion-carga` | `OptimizacionCarga` | ESTIBA |
| `/registrar-envio`, `/cotizar`, `/tracking` | Public pages | none |

### Shared success component

`src/pages/public/RegistroExitosoPage.jsx` exports `RegistroExitosoContent` which accepts:
- `homePath` / `homeLabel` — for `<Link>`-based navigation
- `onHome` — callback for state-reset navigation (renders a `<button>` instead of `<Link>`)

Use `onHome` when the success screen is embedded inside a dashboard and "Volver" should reset local state rather than navigate.
