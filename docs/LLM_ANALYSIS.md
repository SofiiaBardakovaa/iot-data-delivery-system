# LLM delay explanation module

## Purpose

The LLM module implements MF-4 from Vision & Scope. It analyzes server-side event logs,
delivery-attempt history, telemetry timing, and synchronization-session summaries to produce
human-readable explanations of possible causes of delayed delivery, retries, and queue growth.

It is advisory only. It never writes telemetry, changes delivery statuses, acknowledges messages,
or initiates retries.

## API

### `POST /api/v1/analytics/delay-explanations`

Request:

```json
{
  "device_id": "UUID",
  "period_from": "2026-12-16T00:00:00Z",
  "period_to": "2026-12-17T00:00:00Z"
}
```

The period boundaries must include a timezone and `period_from` must precede `period_to`.
The endpoint returns an analysis record with `completed` or `failed` status. If the selected
period contains no telemetry, connectivity events, or synchronization sessions, the API
returns a validation error instead of asking the model to invent an explanation.

### `GET /api/v1/analytics/delay-explanations`

Lists persisted analyses. Optional query parameters: `device_id`, `status`, `limit`, `offset`.

### `GET /api/v1/analytics/delay-explanations/{analysis_id}`

Returns one previously stored analysis without calling the model again.

## Provider configuration

The integration uses the OpenAI-compatible Chat Completions protocol through `httpx`; no
provider-specific SDK is required.

Set in `.env`:

```env
LLM_PROVIDER_URL=http://host.docker.internal:11434/v1/chat/completions
LLM_MODEL_NAME=your-local-model
LLM_API_KEY=
LLM_TIMEOUT_SECONDS=45
LLM_MAX_EVENTS=150
LLM_MAX_ATTEMPTS=200
```

For a hosted provider, set its documented compatible endpoint, model name, and API key.
For a local Ollama service on the Docker host, use `host.docker.internal` from the API container.
Do not commit `.env` or credentials.

## Data flow

1. Validate the requested device, period, and access.
2. Load bounded evidence from `connection_events`, `telemetry_messages`,
   `delivery_attempts`, and `synchronization_sessions`.
3. Build deterministic statistics and a compact evidence context.
4. Send that context to the configured LLM provider with instructions to distinguish facts
   from hypotheses and not to invent missing evidence.
5. Validate the provider JSON using Pydantic response schemas.
6. Persist the status, input summary, model name, structured result or safe error message
   in `llm_analyses`.
7. Return the persisted analysis.

## Persistence and migration

The `llm_analyses` table is introduced by Alembic revision
`0003_llm_analysis_device_uid`. Apply it with:

```bash
docker compose exec api alembic upgrade head
```

The same migration corrects telemetry uniqueness to `(device_id, message_uid)`, matching
the device-scoped identity rule.

## Failure behavior

An absent provider configuration, network failure, timeout, invalid JSON, or schema-invalid
model response creates a `failed` analysis record. Telemetry ingestion, acknowledgements,
synchronization, and dashboard operations remain independent of provider availability.

## Tests

`tests/test_llm_analysis.py` verifies:
- a UID may be reused by a different device but not duplicated within one device;
- successful analysis, persistence, history, and detail retrieval using a fake provider;
- provider failure is persisted and does not prevent subsequent telemetry ingestion.
