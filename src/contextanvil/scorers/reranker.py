"""RerankerScorer: a cross-encoder reads the query and an item together (extra: ``rerank``).

An embedding model reads the query and each item separately and compares two summaries. A
cross-encoder reads them side by side, so it can tell which words answer the question. It is
usually more accurate, but it runs once per (query, item) pair and nothing can be cached ahead.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from contextanvil._shared import shared
from contextanvil.errors import MissingExtraError
from contextanvil.scorers.base import item_text
from contextanvil.types import Item

PairModel = Callable[[str, Sequence[str]], Sequence[float]]
"""Maps ``(query, texts)`` to one raw score (any real number, higher is better) per text."""

RerankerBackend = Literal["auto", "onnx", "torch"]

MAX_PAIR_TOKENS = 512
"""The model reads at most this many tokens of query + text; the rest of a long text is cut."""
_BATCH = 8
"""Small, because a batch is padded to its longest text. The scores do not depend on it."""
_FEATURE = "The reranker"


def _model_file(model_name: str, filename: str) -> str:
    """A file of a model: from a local folder, or downloaded once from Hugging Face.

    A file that was downloaded before is used without asking Hugging Face for a newer one. That
    question can hang for minutes on a bad connection, and a new model would change the scores.
    """
    folder = Path(model_name)
    if folder.is_dir():
        return str(folder / filename)
    hub: Any = importlib.import_module("huggingface_hub")
    try:
        return str(hub.hf_hub_download(model_name, filename, local_files_only=True))
    except FileNotFoundError:  # not downloaded yet
        return str(hub.hf_hub_download(model_name, filename))


def load_onnx_reranker(model_name: str) -> PairModel:
    """Run the model's own ``onnx/model.onnx`` file with ONNX Runtime, without PyTorch."""
    try:
        ort: Any = importlib.import_module("onnxruntime")
        tokenizers: Any = importlib.import_module("tokenizers")
    except ImportError as exc:
        raise MissingExtraError("rerank", _FEATURE) from exc
    tokenizer: Any = tokenizers.Tokenizer.from_file(_model_file(model_name, "tokenizer.json"))
    tokenizer.enable_truncation(MAX_PAIR_TOKENS)
    tokenizer.enable_padding()
    session: Any = ort.InferenceSession(
        _model_file(model_name, "onnx/model.onnx"), providers=["CPUExecutionProvider"]
    )
    wanted = [str(i.name) for i in session.get_inputs()]

    def predict(query: str, texts: Sequence[str]) -> Sequence[float]:
        scores = [0.0] * len(texts)
        # Texts of similar length share a batch, so little time is spent on padding.
        order = sorted(range(len(texts)), key=lambda i: (len(texts[i]), i))
        for start in range(0, len(order), _BATCH):
            batch = order[start : start + _BATCH]
            encoded: list[Any] = tokenizer.encode_batch([(query, texts[i]) for i in batch])
            inputs: dict[str, NDArray[np.int64]] = {
                "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                "attention_mask": np.array([e.attention_mask for e in encoded], dtype=np.int64),
                "token_type_ids": np.array([e.type_ids for e in encoded], dtype=np.int64),
            }
            logits: Any = session.run(None, {name: inputs[name] for name in wanted})[0]
            if logits.shape[1] != 1:
                raise ValueError(f"{model_name} gives {logits.shape[1]} scores per pair, not 1")
            for i, row in zip(batch, logits, strict=True):
                scores[i] = float(row[0])
        return scores

    return predict


def load_torch_reranker(model_name: str) -> PairModel:
    """Run the model with sentence-transformers (PyTorch)."""
    try:
        module: Any = importlib.import_module("sentence_transformers")
        torch: Any = importlib.import_module("torch")
    except ImportError as exc:
        raise MissingExtraError("rerank", _FEATURE) from exc
    model: Any = module.CrossEncoder(model_name, max_length=MAX_PAIR_TOKENS)

    def predict(query: str, texts: Sequence[str]) -> Sequence[float]:
        pairs = [(query, text) for text in texts]
        # Identity: ask for the raw score, whatever the model's own default is.
        # One pair at a time: in a batch, padding changes the last digits of the scores.
        raw: Any = model.predict(
            pairs, batch_size=1, activation_fn=torch.nn.Identity(), show_progress_bar=False
        )
        return [float(value) for value in raw]

    return predict


def load_reranker(model_name: str, backend: RerankerBackend = "auto") -> PairModel:
    """Load a cross-encoder (downloads on first use), or reuse a loaded one.

    ``auto`` uses ONNX Runtime if it is installed and the model comes with an ONNX file, and
    PyTorch otherwise.
    """

    def load() -> PairModel:
        if backend == "onnx":
            return load_onnx_reranker(model_name)
        if backend == "auto":
            try:
                return load_onnx_reranker(model_name)
            except Exception:  # not installed, or no ONNX file for this model
                return load_torch_reranker(model_name)
        return load_torch_reranker(model_name)

    return shared(f"reranker:{backend}", model_name, load)


class RerankerScorer:
    """Scores items with a cross-encoder; raw scores go through a sigmoid into ``[0, 1]``.

    A cross-encoder is strict: a text that answers the question only indirectly can get 0.00004,
    still three times the score of an unrelated one. Six digits keep that difference; with
    fewer, both would be 0, and items that score 0 are never kept.

    Example:
        >>> docs = [Item(id="a", section="docs", content="Refunds take 5 days."),
        ...         Item(id="b", section="docs", content="We ship worldwide.")]
        >>> fake = lambda query, texts: [4.0 if "Refund" in t else -4.0 for t in texts]
        >>> RerankerScorer(fake).score("How long do refunds take?", docs)
        {'a': 0.982014, 'b': 0.017986}
    """

    def __init__(self, model: PairModel) -> None:
        self._model = model

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        if not items:
            return {}
        raw = np.asarray(self._model(query, [item_text(i) for i in items]), dtype=np.float64)
        if raw.shape != (len(items),):
            raise ValueError(f"expected {len(items)} scores, got shape {raw.shape}")
        if not np.isfinite(raw).all():
            raise ValueError("the model returned a score that is not a number")
        # exp() of a huge number would overflow, and the sigmoid is flat out there anyway.
        raw = np.minimum(np.maximum(raw, -50.0), 50.0)
        scores = 1.0 / (1.0 + np.exp(-raw))
        return {item.id: round(float(s), 6) for item, s in zip(items, scores, strict=True)}
