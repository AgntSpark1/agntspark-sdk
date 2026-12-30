# AgntSpark Python SDK

[![CI](https://github.com/AgntSpark1/agntspark-sdk/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/AgntSpark1/agntspark-sdk/actions)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](https://github.com/AgntSpark1/agntspark-sdk)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Documentation](https://img.shields.io/badge/docs-GitHub%20Pages-blue)](https://agntspark1.github.io/agntspark-docs/getting-started/api-keys-and-sdk/)

Python client and CLI for the [AgntSpark](https://agntspark.com) agent hosting API.

This README describes **what this repository actually implements**. Claims below are taken from `agntspark/` source, not from older marketing copy.

## What this SDK is

`agntspark` 1.3.0 is a thin HTTP wrapper around:

- the Gateway REST API at `https://agntapi.agntspark.com/v1` (account API key `agnt_…`)
- each agent's own HTTPS URL (`POST <agent url>/invoke`, access key `agk_…` for private agents)

It can create, list, get, update, deploy, scale, and delete agents; fetch logs and metrics; manage **agent access keys**; and call a running agent.

It does **not** implement:

- user login / registration
- account API key CRUD (`/v1/api-keys`)
- billing, Stripe checkout, or usage reports (`/v1/billing`, `/v1/account/usage`)
- streaming chat / token SSE from an agent
- a workflow engine, multi-agent orchestration, or long-term memory APIs

Model provider fees are billed by OpenAI, Anthropic, or Google. This SDK only sends the bring-your-own provider key (`api_key` on create) to the Gateway. There is no prepaid API-token balance in this package.

## Installation

The package is **not on PyPI** yet (`https://pypi.org/project/agntspark/` returns 404). Install from GitHub:

```bash
pip install "git+https://github.com/AgntSpark1/agntspark-sdk.git"
```

Python **3.9+** (`pyproject.toml`: `requires-python = ">=3.9"`).

Runtime dependencies: `httpx`, `pydantic`, `aiohttp`, `rich`, `click`, `PyYAML`. HTTP is done with `httpx`; `aiohttp` is declared but unused.

For development:

```bash
pip install -e ".[dev]"
```

## Authentication and configuration

`Client` authenticates Gateway calls with `Authorization: Bearer <api_key>`.

Resolution order in `Config.load()` (later wins):

1. Built-in defaults
2. `~/.agntspark/config.yaml` (or `AGNTSPARK_CONFIG_FILE`)
3. `AGNTSPARK_*` environment variables
4. Keyword arguments to `Client(...)`

| Variable | Default | Notes |
|----------|---------|--------|
| `AGNTSPARK_API_KEY` | — | Required. Account API key (`agnt_…`). |
| `AGNTSPARK_API_TOKEN` | — | Fallback if `AGNTSPARK_API_KEY` is unset (`config.py`). Not a prepaid token product. |
| `AGNTSPARK_BASE_URL` | `https://agntapi.agntspark.com/v1` | Gateway base URL, including `/v1`. |
| `AGNTSPARK_TIMEOUT` | `30` | Seconds for Gateway HTTP calls. |
| `AGNTSPARK_MAX_RETRIES` | `3` | Extra attempts after the first try (`max_retries + 1` total). |
| `AGNTSPARK_RETRY_BACKOFF` | `0.5` | Base delay in seconds. |
| `AGNTSPARK_RATE_LIMIT_RPM` | `600` | Client-side token bucket. **Applied only on `*_async` Gateway methods**, not on sync methods. |
| `AGNTSPARK_PROJECT` | — | If set, sent as `X-AgntSpark-Project`. The current Gateway does not read this header. |
| `AGNTSPARK_AGENT_KEY` | — | CLI `invoke --key` default. Agent access key (`agk_…`). |

```yaml
# ~/.agntspark/config.yaml
api_key: agnt_your_account_key
base_url: https://agntapi.agntspark.com/v1
timeout: 30
max_retries: 3
retry_backoff: 0.5
rate_limit_rpm: 600
```

`Client` raises `AuthenticationError` if no API key is found.

There is one client class, `Client`, usable as a sync or async context manager. There is no separate `AsyncClient`.

```python
from agntspark import Client

with Client(api_key="agnt_...") as client:
    ...

async with Client(api_key="agnt_...") as client:
    ...
```

Constructor kwargs forwarded through `Config.load`: `base_url`, `timeout`, `max_retries`, `retry_backoff`, `rate_limit_rpm`. Passing `config=Config(...)` ignores those kwargs.

Retries: HTTP 408/429/500/502/503/504 and `ConnectError` / `ReadTimeout` / `WriteTimeout`. 429 honours `Retry-After` when present. Sync retries use `time.sleep`; async retries use `asyncio.sleep`.

## Quick start

New agents are **private** unless you pass `access="public"`. Creating a private agent returns `access_key` once.

```python
import os

from agntspark import Client, DeployConfig

with Client() as client:  # AGNTSPARK_API_KEY
    agent = client.agents.create(
        name="support",
        model="gpt-4o",
        api_key=os.environ["OPENAI_API_KEY"],  # your provider key, not the AgntSpark key
        deploy=DeployConfig(image="agntspark/template-customer-support:latest"),
    )
    access_key = agent.access_key  # store it; it is not returned again
    print(agent.id, agent.url)

    reply = client.agents.invoke(agent, "How do I reset my password?", access_key=access_key)
    print(reply.output)

    reply = client.agents.invoke(
        agent, "Thanks!", session_id=reply.session_id, access_key=access_key
    )
```

`invoke` talks to the **agent URL**, not the Gateway. It sends only the access key. The account API key is never attached to that request.

Keep deploy resources inside the account plan. During alpha the Gateway enforces per-replica CPU/memory caps (Free: 1 vCPU / 1024 MB; Pro: 2 vCPU / 4096 MB). The SDK itself only validates the wider Pydantic ranges on `ResourceLimits`.

### Async

Most Gateway methods have an `_async` twin (`create_async`, `deploy_async`, …). Log and metric **streams are async-only**.

```python
import asyncio
from agntspark import Client, EventType

async def main():
    async with Client() as client:
        agent = await client.agents.create_async(name="my-bot", model="gpt-4o")
        await client.agents.deploy_async(agent.id)
        async for event in client.agents.stream_logs(agent.id):
            if event.type == EventType.LOG:
                print(event.data.get("message"))

asyncio.run(main())
```

## CLI

Entry point: `agntspark` (`agntspark.cli:main`). Global options: `--api-key`, `--base-url`, `-v/--verbose`.

| Command | What it does |
|---------|----------------|
| `agntspark init` | Prompt for API key and base URL; write `~/.agntspark/config.yaml`. |
| `agntspark deploy <file> [--name] [--wait]` | **Always creates a new agent**, then `POST .../deploy`. Reads YAML/JSON. `--wait` polls `get` for up to ~120s. |
| `agntspark list [--status] [--tag] [--page] [--page-size] [--json]` | List agents. |
| `agntspark logs <agent_id> [--level] [--follow] [--tail]` | Fetch historical logs. `--follow` then opens the SSE stream (no `--async` flag exists). |
| `agntspark metrics <agent_id> [--window]` | Print the metrics snapshot. |
| `agntspark scale <agent_id> up\|down [--count] [--reason]` | Manual replica change. |
| `agntspark delete <agent_id> [--yes]` | Delete; confirms unless `--yes`. |
| `agntspark invoke <agent> <message> [--key] [--session]` | Call the agent. `--key` or `AGNTSPARK_AGENT_KEY`. |
| `agntspark access <agent_id> [public\|private] [--rpm] [--default-rpm]` | Show or patch access / per-IP RPM. |
| `agntspark keys create\|list\|revoke` | Agent access keys. |

There is **no** `login`, `logout`, `billing`, `usage`, or account `api-keys` command.

```bash
agntspark init
agntspark deploy ./agent.yaml --wait
agntspark list --status running
agntspark invoke agt_abc123 "Hello" --key agk_...
agntspark keys create agt_abc123 --label website
agntspark access agt_abc123 private --rpm 30
agntspark logs agt_abc123 --follow
agntspark scale agt_abc123 up --count 1
agntspark delete agt_abc123
```

Example `agent.yaml` (same fields `deploy` reads):

```yaml
name: support
model: gpt-4o
api_key: sk-...          # provider key; do not commit
access: private
deploy:
  image: agntspark/template-customer-support:latest
  replicas: 1
```

## SDK methods and HTTP endpoints

Paths below are relative to `base_url` unless noted. Each method except the two streams has a sync form and an `_async` form.

| SDK method | HTTP |
|------------|------|
| `agents.create(...)` | `POST /agents` |
| `agents.list(...)` | `GET /agents` |
| `agents.get(agent_id)` | `GET /agents/{id}` |
| `agents.update(agent_id, access=, rate_limit_rpm=)` | `PATCH /agents/{id}` |
| `agents.deploy(agent_id, config=)` | `POST /agents/{id}/deploy` |
| `agents.scale(agent_id, direction, count=, reason=)` | `POST /agents/{id}/scale` |
| `agents.delete(agent_id)` | `DELETE /agents/{id}` |
| `agents.logs(...)` | `GET /agents/{id}/logs` |
| `agents.metrics(agent_id, window=)` | `GET /agents/{id}/metrics?window=` |
| `agents.stream_logs(...)` | `GET /agents/{id}/logs/stream` (SSE, async) |
| `agents.stream_metrics(...)` | `GET /agents/{id}/metrics/stream?interval=` (SSE, async) |
| `agents.create_access_key` / `list_access_keys` / `delete_access_key` | `/agents/{id}/access-keys` |
| `agents.invoke(agent, message, session_id=, access_key=)` | `POST <agent url>/invoke` |

`logs()` returns `list[AgentLog]` and drops `has_next` / `next_cursor`. The current Gateway always returns `has_next=false` and `next_cursor=null`.

`invoke` accepts an `AgentResponse`, an agent URL, or an agent id (id triggers one `get`). Timeout defaults to 120s. It does **not** use the Client retry loop or rate limiter.

Invoke body (runtime contract v1): `{"input": "<message>", "session_id": "<optional>"}`. Response: `output`, `session_id`, `agent_id`. There is no streaming invoke in this SDK.

### `create` parameters

| Parameter | Default | Sent to Gateway |
|-----------|---------|-----------------|
| `name` | required | yes |
| `runtime` | omitted (`None`); model default if you construct `AgentConfig` yourself is `python3.12` | if set |
| `framework` | `"custom"` | yes |
| `model` | `"gpt-4o"` | yes |
| `system_prompt` | `None` | if set |
| `deploy` | `None` | if set; Gateway deploys immediately |
| `tags` / `metadata` | `[]` / `{}` | yes |
| `api_key` | `None` | provider BYOK; Gateway stores it encrypted and injects `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` from the model name |
| `access` | omitted | Gateway default is `private` |

`framework` is stored as a string. The hosted default runtime does not load LangChain/AutoGen/CrewAI from this field.

### Deploy fields the SDK will send

`DeployConfig` accepts `replicas`, `resources`, `env`, `image`, `build_path`, `command`, `args`, `health_check_path`, `auto_scale`, `min_replicas`, `max_replicas`, `port`. Omitting `image` and `build_path` is valid; the Gateway then runs its default runtime image.

What the **current Gateway + core runtime** actually apply on deploy: replica count, CPU, memory, env, and image. `build_path` is rejected (`501`). GPU, disk, command/args, custom port, and `health_check_path` are stored or accepted in the schema but are not applied by `agntspark_core.runtime.AgentRuntime.deploy`. Per-agent `auto_scale=true` is honoured as a flag by the Gateway scheduler; min/max replica fields on the deploy config are not what core `auto_scale()` reads.

## Models

Pydantic v2 models live in `agntspark/models.py`. Notable defaults:

- `AgentResponse.access` defaults to `public` **if the JSON omits the field**. Live Gateway responses include `access`.
- `ResourceLimits`: `cpu` 0.1–64, `memory_mb` 128–65536, optional `gpu` / `gpu_type`, `disk_gb`, `ephemeral_storage_gb`.
- `Metrics` includes request/latency/GPU fields. The current Gateway fills CPU, memory, and replica count from Docker and leaves request/latency counters at 0.
- `AgentStatus`: `pending`, `building`, `starting`, `running`, `scaling`, `stopping`, `stopped`, `failed`, `crashed`.

## Exceptions

All inherit from `AgntSparkError` (`message`, `status_code`, `response_body`).

```
AgntSparkError
├── AuthenticationError     # HTTP 401 / 403
├── NotFoundError           # HTTP 404
├── RateLimitError          # HTTP 429, optional retry_after
└── DeploymentError         # HTTP 5xx (Gateway and agent URL)
```

Other 4xx (including Gateway `403 QUOTA_EXCEEDED` and `501` build-not-supported mapped as 5xx/`DeploymentError` only when status ≥ 500) use the base class when status is 400–499 except 401/403/404/429.

Gateway error JSON is `{"code", "message", "details"}`. `Client._handle_error` reads `error` then `message`. Agent invoke errors are either plain text (edge) or `{"error": {"code", "message"}}`.

```python
from agntspark import AgntSparkError, RateLimitError

try:
    agent = client.agents.get("agt_x")
except RateLimitError as e:
    print(e.retry_after)
except AgntSparkError as e:
    print(e.status_code, e.message)
```

## Examples

| File | Description |
|------|-------------|
| [`examples/deploy_agent.py`](./examples/deploy_agent.py) | Create and deploy with plan-sized CPU/memory and a provider key |
| [`examples/monitor_agent.py`](./examples/monitor_agent.py) | Poll metrics and logs |
| [`examples/stream_logs.py`](./examples/stream_logs.py) | SSE log stream |
| [`examples/multi_deploy.py`](./examples/multi_deploy.py) | Create several agents concurrently |

## Development

```bash
git clone https://github.com/AgntSpark1/agntspark-sdk.git
cd agntspark-sdk
pip install -e ".[dev]"
pytest tests/ -v
ruff check agntspark/ tests/
mypy agntspark/
```

CI runs ruff, mypy (`|| true`), and pytest on Python 3.9–3.13.

## Changelog

See [CHANGELOG.md](./CHANGELOG.md). Version in this tree: **1.3.0**.

## License

[MIT](./LICENSE) — Copyright © 2026 AgntSpark LLC
