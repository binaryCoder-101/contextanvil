"""Cache backends. The Redis server is a fake; no test needs a network."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pytest

from contextanvil import Assembler, AssemblerConfig, Budget, ConfigError, MissingExtraError
from contextanvil import cache as cache_module
from contextanvil.cache import (
    DiskCache,
    LRUCache,
    RedisCache,
    TieredCache,
    build_cache,
    get_many,
    protected,
    set_many,
)
from contextanvil.config import CacheConfig


class FakeRedis:
    """The few commands RedisCache uses. Counts round trips, and can go down."""

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.expiry: dict[str, int] = {}
        self.trips = 0
        self.down = False

    def _trip(self) -> None:
        self.trips += 1
        if self.down:
            raise ConnectionError("connection refused")

    def get(self, name: str) -> bytes | None:
        self._trip()
        return self.data.get(name)

    def mget(self, names: list[str]) -> list[bytes | None]:
        self._trip()
        return [self.data.get(name) for name in names]

    def pipeline(self, transaction: bool = True) -> FakePipeline:
        return FakePipeline(self)


class FakePipeline:
    def __init__(self, server: FakeRedis) -> None:
        self.server = server
        self.waiting: list[tuple[str, str, int]] = []

    def set(self, name: str, value: str, ex: int) -> None:
        self.waiting.append((name, value, ex))

    def execute(self) -> None:
        self.server._trip()
        for name, value, ex in self.waiting:
            self.server.data[name] = value.encode()
            self.server.expiry[name] = ex


class OnlyGetAndSet:
    """The smallest thing that counts as a cache."""

    def __init__(self) -> None:
        self.data: dict[tuple[str, str], Any] = {}

    def get(self, namespace: str, key: str) -> Any | None:
        return self.data.get((namespace, key))

    def set(self, namespace: str, key: str, value: Any) -> None:
        self.data[namespace, key] = value


# --- memory ----------------------------------------------------------------------------------


def test_get_set_and_namespaces() -> None:
    cache = LRUCache(maxsize=10)
    cache.set("a", "k", 1)
    cache.set("b", "k", 2)
    assert cache.get("a", "k") == 1
    assert cache.get("b", "k") == 2
    assert cache.get("a", "missing") is None


def test_evicts_least_recently_used() -> None:
    cache = LRUCache(maxsize=2)
    cache.set("n", "a", 1)
    cache.set("n", "b", 2)
    assert cache.get("n", "a") == 1  # "a" is now most recent
    cache.set("n", "c", 3)
    assert cache.get("n", "b") is None
    assert cache.get("n", "a") == 1
    assert len(cache) == 2


def test_clear() -> None:
    cache = LRUCache()
    cache.set("n", "a", 1)
    cache.clear()
    assert len(cache) == 0


def test_rejects_non_positive_size() -> None:
    with pytest.raises(ValueError):
        LRUCache(maxsize=0)


# --- every backend ---------------------------------------------------------------------------


@pytest.mark.parametrize("backend", ["memory", "minimal", "disk", "redis", "tiered"])
def test_backends_return_what_was_stored(backend: str, tmp_path: Path) -> None:
    if backend == "disk":
        pytest.importorskip("diskcache")
    cache = {
        "memory": LRUCache,
        "minimal": OnlyGetAndSet,
        "disk": lambda: DiskCache(tmp_path),
        "redis": lambda: RedisCache(FakeRedis()),
        "tiered": lambda: TieredCache(OnlyGetAndSet()),
    }[backend]()
    values = {"text": "नमस्ते \n", "list": [1, 0.1, "x"], "dict": {"a": None}, "zero": 0}
    set_many(cache, "n", values)
    cache.set("other", "text", "same key, other namespace")
    assert get_many(cache, "n", [*values, "missing"]) == values
    assert cache.get("n", "text") == "नमस्ते \n"
    assert cache.get("n", "missing") is None
    assert get_many(cache, "n", []) == {}
    set_many(cache, "n", {})


def test_disk_cache_survives_a_restart(tmp_path: Path) -> None:
    pytest.importorskip("diskcache")
    first = DiskCache(tmp_path)
    first.set_many("n", {"a": "1", "b": "2"})
    first.close()
    assert DiskCache(tmp_path).get_many("n", ["a", "b", "c"]) == {"a": "1", "b": "2"}


# --- redis -----------------------------------------------------------------------------------


def test_redis_needs_one_round_trip_for_many_keys() -> None:
    server = FakeRedis()
    cache = RedisCache(server, ttl_s=60)
    cache.set_many("n", {str(i): i for i in range(100)})
    assert len(cache.get_many("n", map(str, range(100)))) == 100
    assert server.trips == 2
    assert set(server.expiry.values()) == {60}
    assert json.loads(server.data["contextanvil:n:7"]) == 7


def test_redis_treats_foreign_data_as_not_found() -> None:
    server = FakeRedis()
    server.data = {"contextanvil:n:a": b"\x80not json", "contextanvil:n:b": b"1"}
    assert RedisCache(server).get_many("n", ["a", "b"]) == {"b": 1}


def test_redis_rejects_a_bad_expiry() -> None:
    with pytest.raises(ValueError):
        RedisCache(FakeRedis(), ttl_s=0)


# --- memory in front of a store ----------------------------------------------------------------


def test_tiered_cache_asks_the_store_once() -> None:
    server = FakeRedis()
    TieredCache(RedisCache(server)).set_many("n", {"a": 1, "b": 2})
    server.trips = 0
    cache = TieredCache(RedisCache(server))  # a second program
    assert cache.get_many("n", ["a", "b"]) == {"a": 1, "b": 2}
    assert cache.get_many("n", ["a", "b"]) == {"a": 1, "b": 2}
    assert cache.get("n", "a") == 1
    assert server.trips == 1


def test_a_broken_store_is_left_alone_and_tried_again_later(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = [100.0]
    monkeypatch.setattr(cache_module.time, "monotonic", lambda: now[0])
    server = FakeRedis()
    server.down = True
    cache = TieredCache(RedisCache(server), retry_after_s=30)
    assert cache.get("n", "a") is None
    cache.set("n", "a", 1)
    assert cache.get("n", "a") == 1  # from memory
    assert server.trips == 1  # one failure, then no more waiting
    assert cache.problem == (
        "RedisCache failed (ConnectionError: connection refused); results are kept in memory only."
    )
    server.down = False
    now[0] += 31
    cache.set("n", "b", 2)
    assert cache.problem is None
    assert TieredCache(RedisCache(server)).get("n", "b") == 2


def test_protected_wraps_only_caches_that_can_fail() -> None:
    memory, tiered = LRUCache(), TieredCache(LRUCache())
    assert protected(memory) is memory
    assert protected(tiered) is tiered
    assert isinstance(protected(OnlyGetAndSet()), TieredCache)


# --- config ----------------------------------------------------------------------------------


def test_the_default_cache_is_one_for_the_whole_program() -> None:
    assert build_cache(CacheConfig()) is build_cache(CacheConfig())


def test_disk_backend_uses_its_folder(tmp_path: Path) -> None:
    pytest.importorskip("diskcache")
    config = CacheConfig(backend="disk", dir=str(tmp_path / "c"))
    build_cache(config).set("n", "k", "v")
    assert build_cache(config).get("n", "k") == "v"


def test_unusable_folder_is_a_config_error(tmp_path: Path) -> None:
    pytest.importorskip("diskcache")
    file = tmp_path / "file"
    file.write_text("not a folder")
    with pytest.raises(ConfigError, match="cannot use the cache folder"):
        build_cache(CacheConfig(backend="disk", dir=str(file)))


def test_redis_backend_reads_the_address_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Any] = {}

    class Redis:
        @staticmethod
        def from_url(url: str, **options: Any) -> FakeRedis:
            seen.update(url=url, **options)
            return FakeRedis()

    config = CacheConfig(backend="redis", redis_url_env="MY_REDIS", redis_ttl_days=0.5)
    monkeypatch.delenv("MY_REDIS", raising=False)
    with pytest.raises(ConfigError, match="MY_REDIS"):
        build_cache(config)
    monkeypatch.setenv("MY_REDIS", "redis://user:secret@host:6379/0")
    monkeypatch.setattr(cache_module.importlib, "import_module", lambda name: _module(Redis))
    cache = build_cache(config)
    cache.set("n", "k", "v")
    assert cache.get("n", "k") == "v"
    assert seen["url"] == "redis://user:secret@host:6379/0"
    assert seen["socket_timeout"] == seen["socket_connect_timeout"] == 0.5


def _module(redis_class: type) -> Any:
    return type("redis", (), {"Redis": redis_class})


def test_missing_packages_say_what_to_install(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(name: str) -> Any:
        raise ImportError(name)

    monkeypatch.setenv("REDIS_URL", "redis://localhost")
    monkeypatch.setattr(cache_module.importlib, "import_module", missing)
    with pytest.raises(ConfigError, match="pip install redis"):
        build_cache(CacheConfig(backend="redis"))
    with pytest.raises(MissingExtraError, match=r"contextanvil\[llm\]"):
        build_cache(CacheConfig(backend="disk"))


def test_the_cache_is_not_part_of_the_config_hash() -> None:
    plain = AssemblerConfig()
    other = AssemblerConfig.from_dict({"cache": {"backend": "redis", "redis_ttl_days": 1}})
    assert plain.config_hash() == other.config_hash()
    changed = AssemblerConfig.from_dict({"scorer_timeout_s": 3})
    assert plain.config_hash() != changed.config_hash()


# --- in the assembler ------------------------------------------------------------------------


class BrokenStore:
    def get(self, namespace: str, key: str) -> Any | None:
        raise OSError("disk full")

    def set(self, namespace: str, key: str, value: Any) -> None:
        raise OSError("disk full")

    def get_many(self, namespace: str, keys: Iterable[str]) -> dict[str, Any]:
        raise OSError("disk full")

    def set_many(self, namespace: str, values: Mapping[str, Any]) -> None:
        raise OSError("disk full")


class CountingEncoder:
    """Stands in for load_encoder's result; every new object is a "newly loaded" model."""

    calls = 0

    def encode(self, sentences: list[str]) -> list[list[float]]:
        type(self).calls += len(sentences)
        return [[1.0 + t.count("refund"), 1.0 + t.count("ship"), 1 / 3] for t in sentences]


@pytest.fixture
def encoder(monkeypatch: pytest.MonkeyPatch) -> type[CountingEncoder]:
    CountingEncoder.calls = 0
    monkeypatch.setattr(
        "contextanvil.scorers.composite.load_encoder", lambda name, feature: CountingEncoder()
    )
    return CountingEncoder


def embedding_config(**cache: Any) -> AssemblerConfig:
    return AssemblerConfig.from_dict({"scoring": {"docs": "embedding"}, "cache": cache})


DOCS = ["refund rules", "we ship today", "refund and ship"]


def test_a_broken_cache_changes_nothing_but_adds_a_warning(encoder: type[CountingEncoder]) -> None:
    budget = Budget(total=60)
    healthy = Assembler("gpt-4o-mini", budget, embedding_config())
    broken = Assembler("gpt-4o-mini", budget, embedding_config(), cache=BrokenStore())
    a, b = healthy.build("refund?", docs=DOCS), broken.build("refund?", docs=DOCS)
    assert (a.messages, a.report.decisions) == (b.messages, b.report.decisions)
    assert not any("failed" in w for w in a.report.warnings)
    assert [w for w in b.report.warnings if "failed" in w] == [
        "BrokenStore failed (OSError: disk full); results are kept in memory only."
    ]


def test_embeddings_survive_a_restart(encoder: type[CountingEncoder], tmp_path: Path) -> None:
    pytest.importorskip("diskcache")
    config = embedding_config(backend="disk", dir=str(tmp_path))
    first = Assembler("gpt-4o-mini", Budget(total=60), config).build("refund?", docs=DOCS)
    encoder.calls = 0
    second = Assembler("gpt-4o-mini", Budget(total=60), config).build("refund?", docs=DOCS)
    assert encoder.calls == 0
    assert second.messages == first.messages
    assert second.report.decisions == first.report.decisions


def test_two_models_never_share_embeddings(encoder: type[CountingEncoder]) -> None:
    store = LRUCache()
    for name in ("model-a", "model-b", "model-a"):
        config = AssemblerConfig.from_dict(
            {"scoring": {"docs": "embedding", "embedding_model": name}}
        )
        Assembler("gpt-4o-mini", Budget(total=60), config, cache=store).build("refund?", docs=DOCS)
    # "warm-up", the question and three documents for each model, and nothing the third time.
    assert encoder.calls == 2 * 5
