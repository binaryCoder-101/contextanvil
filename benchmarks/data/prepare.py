"""Rebuild the committed dataset files from their sources, at pinned revisions.

    uv run --group bench python -m benchmarks.data.prepare

* ``bfcl_v3_simple.jsonl``: BFCL v3 ``simple`` questions joined with their possible answers
  (one line per question, fields ``id``, ``question``, ``function``, ``ground_truth``).
* ``hotpot_dev_distractor_sample.jsonl``: the first 50 questions of HotpotQA's distractor
  validation split, in HotpotQA's original JSON layout.

Both are downloaded from Hugging Face (no account needed). Licenses: ``LICENSES.md``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from benchmarks.suites import doc_qa, tool_selection

BFCL_REPO = "gorilla-llm/Berkeley-Function-Calling-Leaderboard"
BFCL_REVISION = "61fc0608cfd831fcfbbaa676ebdfef0ed963eeda"
HOTPOT_QUESTIONS = doc_qa.POOL_QUESTIONS


def _read_jsonl(path: str) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def prepare_bfcl() -> int:
    from huggingface_hub import hf_hub_download

    def fetch(name: str) -> list[dict[str, Any]]:
        local = hf_hub_download(BFCL_REPO, name, revision=BFCL_REVISION, repo_type="dataset")
        return _read_jsonl(local)

    questions = fetch("BFCL_v3_simple.json")
    answers = {a["id"]: a["ground_truth"] for a in fetch("possible_answer/BFCL_v3_simple.json")}
    records = [
        {
            "id": q["id"],
            "question": q["question"],
            "function": q["function"][0],
            "ground_truth": answers[q["id"]][0],
        }
        for q in questions
    ]
    _write_jsonl(tool_selection.DATA_FILE, records)
    return len(records)


def prepare_hotpot() -> int:
    records = doc_qa.load_records("hub")[:HOTPOT_QUESTIONS]
    _write_jsonl(doc_qa.DATA_FILE, records)
    return len(records)


def main() -> None:
    print(f"BFCL simple: {prepare_bfcl()} questions -> {tool_selection.DATA_FILE}")
    print(f"HotpotQA: {prepare_hotpot()} questions -> {doc_qa.DATA_FILE}")


if __name__ == "__main__":
    main()
