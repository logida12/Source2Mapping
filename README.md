# RAINAI Data Mapping Studio

An AI agent that drafts source-to-target mapping (STM) specs, explains each
mapping with evidence, lets a reviewer approve or correct it, and turns the
approved spec into load SQL that can be validated and deployed.

## Layout

```
rainai/
├── backend/            FastAPI service + mapping agent (Python 3.11+)
│   ├── app/
│   │   ├── main.py         app factory, mounts /v1 and serves the UI
│   │   ├── config.py       settings (env vars, RAINAI_*)
│   │   ├── api/routes/     one module per /v1 resource
│   │   ├── agent/          profiling, joins, matching, rules, SQL generation
│   │   ├── models/         Pydantic models (spec schema, jobs, deployments)
│   │   ├── services/       job orchestration, validation, deployment
│   │   └── storage/        job / spec / library persistence
│   └── tests/
├── frontend/           Angular app (stages: discover → map → transform → validate → deploy)
├── samples/            sample inputs: one table (crm_customer, erp_orders) and four joined tables (retail_orders)
├── docs/               architecture, API and spec schema
└── reference-build/    the earlier prebuilt UI, kept for reference
```

## Quick start

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
uvicorn app.main:app --reload        # http://127.0.0.1:8000/docs
pytest
```

```bash
cd frontend && npm install && npm start   # http://localhost:4200, proxies /v1 to :8000
```

## Run with Docker

One container serves the UI at `/` and the API at `/v1`:

```bash
docker compose up --build -d      # http://127.0.0.1:8000  (API docs: /docs)
```

Or without Compose:

```bash
docker build -t rainai-studio . && docker run -p 127.0.0.1:8000:8000 rainai-studio
```

The image builds and serves `frontend/`. The earlier prebuilt UI
(`UI_BUILD=reference`) has no sign-in, so it no longer works with this API.
The port is bound to `127.0.0.1`, so only this machine can open the app.

Settings come from `.env` (copy `.env.example`). Data lives in the
`rainai-data` volume. The image runs as a non-root user and has a
`/healthz` health check.

### Signing in

The app always opens on the sign-in page. While there are no accounts, that page has a
button to create the admin account; there is no default password. That admin adds everyone else on the **Users** page. If no admin can sign in:

```bash
docker compose exec rainai python -m app.reset_password USERNAME
```

Before opening the app to other computers, put it behind HTTPS, set
`RAINAI_COOKIE_SECURE=true`, and have the proxy pass the original `Host` header on.

Without a backend, the UI runs in demo mode from the spec embedded in
`index.html` (`window.STM_API = null`).
