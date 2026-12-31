# Demo API

The backend of the demo. It fits a prompt into a token budget with ContextAnvil and returns the
prompt together with the report of what was kept and why. The website that shows it is in [demo/web](../web/README.md).
The website also works without it, with stored examples only. With it, visitors can paste a prompt of their own
and ask a model live.

## Run it

```bash
make demo-api      # http://localhost:8000/docs shows all endpoints and lets you try them
make demo-image    # the same as a Docker image, with the reranker's weights inside
make demo-smoke    # checks a running server: every endpoint, and /assemble within 300 ms
```

The first start without Docker downloads the reranker (about 90 MB). Without a key, everything
works except live answers. To allow those locally, add `--env-file .env` to the `uvicorn`
command from the Makefile; the server never reads `.env` by itself.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | Status, version, and whether the reranker is loaded |
| GET | `/scenarios` | The four examples, with their sizes |
| GET | `/scenarios/{id}` | Everything in one example |
| POST | `/assemble` | Builds a prompt for an example (`scenario_id`) or your own input (`custom`) |
| POST | `/assemble/sweep` | Builds the same prompt for all 101 positions of the website's slider, and returns the reports |
| GET | `/scenarios/{id}/answers` | All stored answers for one example |
| GET | `/answers` | The stored answer for an example, a strategy and the closest budget step |
| POST | `/answers/live` | Asks a model with three prompts made from your own input, and streams the answers |

`budget` is the most tokens the *prompt* may have; 256 more are reserved for the answer. Errors are
JSON with one readable sentence in `detail`, except for a body over 1 MB (plain text, status 413).

`/assemble/sweep` lists every different decision once in `decisions`. Each entry of `builds` has a report without
its decisions, and their places in that list. A budget that is too small for the prompt is left out.

`/answers/live` sends [server-sent events](https://developer.mozilla.org/docs/Web/API/Server-sent_events).
The data of each one is JSON: `{"strategy", "delta"}` for a piece of text, then
`{"strategy", "done", "prompt_tokens", "cost_usd", "latency_ms"}`, or `{"strategy", "error"}`.

## Scenarios

`scenarios/*.yaml`, checked when the server starts. Two are written by hand and two come from public
benchmarks ([sources and licenses](scenarios/LICENSES.md)). They are examples that show how the library
works, not measurements: for those, see the [benchmark results](../../benchmarks/results/REPORT.md).

## Stored answers

`answers.parquet` has one answer per scenario, strategy and budget step (1,000 to 32,000 tokens).

They come from `gpt-4o-mini`, asked once on 2026-12-28. With `--fake-llm` the file gets free placeholders
instead, which the API marks with `"placeholder": true`.

`make demo-answers` asks the real model. It shows the price first (about 2 cents with `gpt-4o-mini`) and
waits for a yes. Run it again when a scenario or the library's selection changes; a test notices that.

## Limits

They apply to visitors' own input.

| Limit | Value |
|---|---|
| Size | 50,000 tokens, 200 documents, 300 tools, 200 messages, 1 MB |
| `/assemble` with own input | 20 per minute and address |
| `/assemble/sweep` with own input | 5 per minute and address, without the reranker and the summary |
| `/answers/live` | 5 per hour and address |
| Spending with the server's key | `DAILY_SPEND_CAP_USD` per day (UTC), over all visitors |

The highest possible price of a request is reserved before the model is called, and corrected
afterwards. If the counter cannot be reached, nothing is spent. A visitor can send a key of their own in the
`X-User-Api-Key` header: it is used for that request only, never logged or stored, and does not count
towards the cap. The logs are JSON lines with a request id, and never contain what a visitor wrote.

## Settings

Environment variables. None is required.

| Name | Meaning |
|---|---|
| `OPENAI_API_KEY` | Pays for live answers. Without it, visitors need their own key |
| `DEMO_MODEL` | The model that answers, a LiteLLM name. Default `gpt-4o-mini`; the server's key must fit it |
| `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN` | Where the day's spending is counted. Without them it is counted in memory and starts at zero after every restart |
| `DAILY_SPEND_CAP_USD` | Default 2.00 |
| `ALLOWED_ORIGINS` | Websites whose pages may call the API, separated by commas. Default `http://localhost:3000` |
| `TRUSTED_PROXIES` | How many proxies stand in front of the server. Default 0. If it is too low, visitors share one limit; if it is too high, they can get around it |

## Hosting

One container with about 1 GB of memory is enough. Run only one: the rate limits are counted in memory. The
image listens on `PORT` (default 8000). This project does not host it: the
website works without it. These are starting points for your own host; they have not been tried yet.

**Fly.io**

```bash
fly launch --no-deploy --dockerfile demo/api/Dockerfile --internal-port 8000
fly secrets set OPENAI_API_KEY=... UPSTASH_REDIS_REST_URL=... UPSTASH_REDIS_REST_TOKEN=...
fly deploy --ha=false
```

**Google Cloud Run** (after pushing the image to a registry it can read)

```bash
gcloud run deploy contextanvil-demo --image IMAGE --port 8000 --memory 2Gi --max-instances 1 \
  --allow-unauthenticated
```

Set the variables above in the service's settings, the secret ones through Secret Manager.

## Files

`main.py` endpoints and startup · `schemas.py` everything that goes in and out · `engine.py` builds prompts ·
`guards.py` limits · `live.py` asks the model · `answers.py` stored answers · `logs.py` · `settings.py` ·
`precompute.py` writes `answers.parquet` · `export_examples.py`
writes the examples for the website without a server · `build_scenarios.py` · `export_openapi.py` writes `openapi.json` ·
`smoke.py`
