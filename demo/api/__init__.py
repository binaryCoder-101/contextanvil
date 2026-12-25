"""The backend of the demo: try the library on ready-made scenarios or on your own input."""

import os

# Before anything imports LiteLLM. In its default mode it reads a .env file by itself, so a
# server started for a quick look could spend money without anybody having given it a key.
os.environ.setdefault("LITELLM_MODE", "PRODUCTION")
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")  # no download at startup
