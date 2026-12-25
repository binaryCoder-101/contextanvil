"""The server's settings. They come from environment variables, never from a file in the repo."""

from __future__ import annotations

import os
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field, SecretStr

MAX_ANSWER_TOKENS = 256
"""The longest answer a model may write, as in the benchmark."""


class Settings(BaseModel):
    """See ``demo/api/README.md`` for what each variable does."""

    model_config = ConfigDict(frozen=True)

    model: str = "gpt-4o-mini"
    """The model that answers (a LiteLLM name). Prompts are counted with its tokenizer."""
    server_key: SecretStr | None = None
    """Pays for live answers. Without it, visitors need a key of their own."""
    redis_url: str | None = Field(default=None, pattern="^https://")
    redis_token: SecretStr | None = None
    daily_spend_cap_usd: float = Field(default=2.0, ge=0, allow_inf_nan=False)
    allowed_origins: tuple[str, ...] = ("http://localhost:3000",)
    trusted_proxies: int = Field(default=0, ge=0)
    """How many proxies stand in front of the server and add to ``X-Forwarded-For``."""

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Settings:
        """Read the environment. An empty variable counts as not set.

        Example:
            >>> Settings.from_env({"ALLOWED_ORIGINS": "https://a.example, https://b.example",
            ...                    "DAILY_SPEND_CAP_USD": ""}).allowed_origins
            ('https://a.example', 'https://b.example')
        """
        names = {
            "model": "DEMO_MODEL",
            "server_key": "OPENAI_API_KEY",
            "redis_url": "UPSTASH_REDIS_REST_URL",
            "redis_token": "UPSTASH_REDIS_REST_TOKEN",
            "daily_spend_cap_usd": "DAILY_SPEND_CAP_USD",
            "trusted_proxies": "TRUSTED_PROXIES",
        }
        values: dict[str, object] = {
            field: value for field, name in names.items() if (value := env.get(name, "").strip())
        }
        origins = tuple(o.strip() for o in env.get("ALLOWED_ORIGINS", "").split(",") if o.strip())
        if origins:
            values["allowed_origins"] = origins
        return cls.model_validate(values)

    @property
    def tokenizer_model(self) -> str:
        """The model name without its provider prefix."""
        return self.model.split("/")[-1]
