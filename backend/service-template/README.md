# Backend service template

Copy this directory to `backend/services/<service-name>`, then replace the
example model and migration with the service's own schema.

## Local setup

```bash
cd backend/services/<service-name>
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

The service listens on port 8000. `GET /health` checks the database connection,
and `GET /metrics` exposes Prometheus metrics. Configuration uses the
`SERVICE_` environment prefix; set `SERVICE_DATABASE_URL` and `SERVICE_NAME`
when adapting the template.

## Tests and style

```bash
ruff check app tests
pytest
```

Tests use an isolated SQLite database and `httpx.MockTransport` for
service-to-service calls. The HTTP helper applies a timeout, retries safe
read-only requests after transport errors or server errors, and forwards the
current `X-Request-ID`. Configure those limits from the service settings and
pass them to the client:

```python
client = ServiceHttpClient(
    dependency_url,
    timeout=settings.http_timeout_seconds,
    retries=settings.http_retries,
)
```

It deliberately does not retry POST requests.

## Database changes

Define ORM models in `app/models.py` and generate migrations with:

```bash
alembic revision --autogenerate -m "describe schema change"
alembic upgrade head
```

Review generated migrations before committing them. The included migration
demonstrates creating and dropping a table; production startup applies
migrations before starting the API.
