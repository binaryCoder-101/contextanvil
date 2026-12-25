"""Loaded models are shared, and each does its work only once."""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from contextanvil import encoder
from contextanvil._shared import shared
from contextanvil.compressors.llmlingua import _QuickForward
from contextanvil.scorers import reranker


def test_threads_wait_for_one_load() -> None:
    loads: list[int] = []

    def load() -> object:
        loads.append(1)
        time.sleep(0.02)
        return object()

    results: list[object] = []
    threads = [
        threading.Thread(target=lambda: results.append(shared("k", "m", load))) for _ in range(8)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(loads) == 1
    assert len({id(r) for r in results}) == 1
    assert shared("k", "other", object) is not results[0]


def test_a_failed_load_is_tried_again() -> None:
    def fail() -> str:
        raise OSError("offline")

    with pytest.raises(OSError):
        shared("k", "m", fail)
    assert shared("k", "m", lambda: "loaded") == "loaded"


def test_encoder_is_loaded_once_and_encodes_texts_one_by_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[int, int]] = []

    class Model:
        def __init__(self, name: str) -> None:
            pass

        def encode(self, texts: list[str], batch_size: int, show_progress_bar: bool) -> Any:
            calls.append((len(texts), batch_size))
            return np.ones((len(texts), 2))

    module = SimpleNamespace(SentenceTransformer=Model)
    monkeypatch.setattr(encoder.importlib, "import_module", lambda name: module)
    first = encoder.load_encoder("m")
    assert encoder.load_encoder("m") is first
    assert encoder.load_encoder("other") is not first
    first.encode(["a", "b", "c"])
    assert calls == [(3, 1)]


def test_reranker_is_loaded_once_per_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reranker, "load_onnx_reranker", lambda name: object())
    monkeypatch.setattr(reranker, "load_torch_reranker", lambda name: object())
    assert reranker.load_reranker("m") is reranker.load_reranker("m")
    assert reranker.load_reranker("m", "torch") is not reranker.load_reranker("m", "onnx")


def test_a_damaged_vector_in_the_cache_is_computed_again() -> None:
    row = np.array([0.6, 0.8])
    assert np.array_equal(encoder._unpack(encoder._pack(row)), row)
    for damaged in ("", "AAAA", "not base64!", 5, None, encoder._pack(np.array([np.nan]))):
        assert encoder._unpack(damaged) is None


def test_quick_forward_skips_padding_and_repeated_runs() -> None:
    torch = pytest.importorskip("torch")
    seen: list[tuple[int, ...]] = []

    class Model:
        config = "kept"

        def __call__(self, input_ids: Any, attention_mask: Any) -> Any:
            seen.append(tuple(input_ids.shape))
            assert attention_mask.shape == input_ids.shape
            return SimpleNamespace(logits=torch.stack([input_ids * 1.0, input_ids * 2.0], dim=-1))

    quick = _QuickForward(Model(), torch)
    assert quick.config == "kept"
    ids = torch.tensor([[5, 6, 7, 0, 0, 0], [5, 0, 0, 0, 0, 0]])
    for _ in range(2):  # the second rate
        logits = quick(input_ids=ids, attention_mask=ids > 0).logits
        assert logits.shape == (2, 6, 2)
        assert logits[0, :, 1].tolist() == [10, 12, 14, 0, 0, 0]
    assert seen == [(2, 3)]
    quick(input_ids=ids + 1, attention_mask=ids > 0)
    assert seen == [(2, 3), (2, 3)]
