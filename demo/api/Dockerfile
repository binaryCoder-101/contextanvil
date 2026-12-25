# The demo API as one image, with the reranker's weights inside, so that it starts fast and
# needs no download. Build it from the root of the repository:
#
#   docker build -f demo/api/Dockerfile -t contextanvil-demo .
#   docker run --rm -p 8000:8000 contextanvil-demo

FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# First only what the packages depend on: this slow step is reused until the lock file changes.
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --group demo --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --group demo --no-editable
# The build fails here if a download does; otherwise the server would quietly run without it.
ENV HF_HOME=/models/huggingface TIKTOKEN_CACHE_DIR=/models/tiktoken
RUN .venv/bin/python -c "\
from contextanvil.scorers.reranker import load_reranker; \
from contextanvil.tokenizers import get_tokenizer; \
load_reranker('cross-encoder/ms-marco-MiniLM-L-6-v2', 'onnx')('question', ['text']); \
name = get_tokenizer('gpt-4o-mini').name; \
assert name.startswith('tiktoken:'), name"

FROM python:3.12-slim
RUN useradd --uid 1000 demo
WORKDIR /app
COPY --from=build /app/.venv ./.venv
COPY --from=build /models /models
COPY benchmarks ./benchmarks
COPY demo ./demo
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PORT=8000 \
    HF_HOME=/models/huggingface HF_HUB_OFFLINE=1 TIKTOKEN_CACHE_DIR=/models/tiktoken
USER demo
EXPOSE 8000
HEALTHCHECK --start-period=60s CMD ["python", "-c", \
    "import os, urllib.request as r; r.urlopen(f'http://localhost:{os.environ[\"PORT\"]}/health')"]
# The app writes its own log lines and reads X-Forwarded-For itself (see TRUSTED_PROXIES).
CMD ["sh", "-c", "exec uvicorn demo.api.main:app --host 0.0.0.0 --port $PORT --no-access-log --no-proxy-headers"]
