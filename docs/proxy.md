# Proxy

The proxy is a small server that speaks OpenAI's chat API. It makes each prompt fit the budget and
passes it on to the model. An app that already uses OpenAI only needs another base URL.

```bash
pip install "contextanvil[proxy]"
export OPENAI_API_KEY=...            # the proxy uses the provider keys of its own environment
python -m contextanvil.proxy --config contextanvil.yaml --port 8787
```

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8787/v1", api_key="unused")
client.chat.completions.create(model="gpt-4o-mini", messages=messages, tools=tools)
```

`--config` is a YAML file with the assembler's settings. Without it, the budget is the model's
whole context window. The `model` may be any that LiteLLM knows.

## Endpoints

**`POST /v1/chat/completions`** takes an OpenAI request, streaming included, plus one optional field:

```json
{
  "model": "gpt-4o-mini",
  "messages": [{"role": "user", "content": "How long do refunds take?"}],
  "contextanvil": {
    "docs": [{"id": "refunds", "text": "Refunds take 5 business days."}],
    "budget": {"total": 4000, "reserve_output": 500}
  }
}
```

With the `openai` package, pass it as `extra_body={"contextanvil": {...}}`. The messages are read
as described in [integrations](integrations.md#a-list-of-messages).

**`GET /v1/contextanvil/reports/{id}`** returns the report of a request: what was kept, shortened or
dropped, and why. The id is in the response header `x-contextanvil-report-id`. The latest 500
reports are kept in memory, so they are gone after a restart.

Errors have OpenAI's format. A prompt whose required parts do not fit gives status 400 with the code
`context_length_exceeded`.

## Security

> [!WARNING]
> Whoever can reach the proxy can spend your money, because it uses your provider keys.

- By default it only answers requests from this computer.
- To allow other computers, set `CONTEXTANVIL_PROXY_KEY` to a long random secret and pass
  `--host 0.0.0.0`. Without the secret the proxy does not start. Callers send it as their API key
  (`Authorization: Bearer ...`). Put a server with HTTPS in front, or the secret can be read on
  the way.
- Only options from a fixed list are passed on. Others, such as `api_base`, are refused with
  status 400: it would send your provider key to a server that the caller chose.
- Reports quote parts of the prompts. Their ids cannot be guessed, but anyone with an id (and the
  secret, if there is one) can read that report.

## Limits

- Only chat completions. There is no `/v1/models`, no embeddings, no Responses API.
- There is no rate limit, no spending limit and no retry.
- One process keeps its own reports, so with several processes behind one address a report may not
  be found.
