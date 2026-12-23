"""Document QA: answer from a few right paragraphs among many (PLAN §7.3, suite 2).

Data: HotpotQA, distractor setting, validation split (CC BY-SA 4.0). Each question comes with
10 paragraphs, 2 of which hold the answer. Paragraphs from other questions are added to reach
each size in ``sizes`` (e.g. 20, 50, 100), and the docs are shuffled with a fixed seed.

``source: bundled`` reads the first 50 questions committed in ``benchmarks/data/``;
``source: hub`` downloads the full split from Hugging Face at a pinned revision. Extra
paragraphs always come from the first ``max(questions, POOL_QUESTIONS)`` questions, so both
sources build the same samples for the same settings.
"""

from __future__ import annotations

import importlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from benchmarks.config import SuiteConfig
from benchmarks.suites.base import Sample, rng_for

DATA_FILE = Path(__file__).parent.parent / "data" / "hotpot_dev_distractor_sample.jsonl"
HUB_REPO = "hotpotqa/hotpot_qa"
HUB_REVISION = "1908d6afbbead072334abe2965f91bd2709910ab"
HUB_FILE = "distractor/validation-00000-of-00001.parquet"
POOL_QUESTIONS = 50
"""Extra paragraphs are drawn from at least this many questions (all of the bundled file)."""


def from_parquet_row(row: dict[str, Any]) -> dict[str, Any]:
    """A Hugging Face row in HotpotQA's original JSON layout."""
    facts = row["supporting_facts"]
    context = row["context"]
    return {
        "_id": row["id"],
        "question": row["question"],
        "answer": row["answer"],
        "supporting_facts": [list(p) for p in zip(facts["title"], facts["sent_id"], strict=True)],
        "context": [list(p) for p in zip(context["title"], context["sentences"], strict=True)],
    }


def load_records(source: str, path: Path = DATA_FILE) -> list[dict[str, Any]]:
    """Questions in HotpotQA's JSON layout: ``_id``, ``question``, ``answer``,
    ``supporting_facts`` ([title, sentence index]) and ``context`` ([title, sentences])."""
    if source == "bundled":
        with path.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    hub: Any = importlib.import_module("huggingface_hub")
    parquet: Any = importlib.import_module("pyarrow.parquet")
    local = hub.hf_hub_download(
        repo_id=HUB_REPO, filename=HUB_FILE, revision=HUB_REVISION, repo_type="dataset"
    )
    return [from_parquet_row(r) for r in parquet.read_table(local).to_pylist()]


def paragraph_text(sentences: Sequence[str]) -> str:
    return "".join(sentences).strip()


def evidence(record: dict[str, Any]) -> tuple[str, ...]:
    """The supporting sentences (a few HotpotQA facts point past the paragraph: skipped)."""
    sentences = {str(title): list(s) for title, s in record["context"]}
    found: list[str] = []
    for title, index in record["supporting_facts"]:
        paragraph = sentences.get(str(title), [])
        if 0 <= int(index) < len(paragraph) and paragraph[int(index)].strip():
            found.append(str(paragraph[int(index)]).strip())
    return tuple(found)


def load(config: SuiteConfig, seed: int, path: Path = DATA_FILE) -> list[Sample]:
    """``config.questions`` questions x ``config.sizes`` candidate-document counts."""
    records = load_records(config.source, path)
    if config.questions > len(records):
        raise ValueError(f"only {len(records)} doc QA questions available from {config.source}")
    pool: dict[str, str] = {}  # title -> text, first occurrence wins
    for record in records[: max(config.questions, POOL_QUESTIONS)]:
        for title, sentences in record["context"]:
            pool.setdefault(str(title), paragraph_text(sentences))

    samples: list[Sample] = []
    for record in records[: config.questions]:
        own = [
            {"id": str(title), "text": paragraph_text(sentences)}
            for title, sentences in record["context"]
        ]
        own_titles = {d["id"] for d in own}
        others = sorted(t for t in pool if t not in own_titles)
        for size in config.sizes:
            extra = size - len(own)
            if extra < 0 or extra > len(others):
                raise ValueError(f"cannot build {size} docs for question {record['_id']}")
            rng = rng_for(seed, "docs", record["_id"], size)
            docs = [*own, *({"id": t, "text": pool[t]} for t in rng.sample(others, extra))]
            rng.shuffle(docs)
            samples.append(
                Sample(
                    id=f"{record['_id']}/{size}",
                    suite="doc_qa",
                    task="qa",
                    query=str(record["question"]),
                    true_profile="docs",
                    gold={"answer": str(record["answer"])},
                    size=size,
                    evidence_text=evidence(record),
                    docs=tuple(docs),
                    meta={"source_id": record["_id"]},
                )
            )
    return samples
