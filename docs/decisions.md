# Decisions

One short entry per place where the spec was ambiguous and a choice was made.

## M1: Data model, tokenizers, normalization

1. **Normalization lives in `normalize.py`.** §2 has no module for it; a separate module
   keeps `assembler.py` small. `normalize_inputs()` returns a frozen `NormalizedInput`.
2. **History item content.** A plain `{"role", "content": str}` message is stored as the
   string; any other message (tool calls, multimodal parts, `name`, ...) is stored as the
   full message dict, so nothing is lost when it is rendered back.
3. **Turn index.** `turn` = number of user messages seen so far, minus one (minimum 0).
   Messages before the first user message are turn 0.
4. **Tool-call groups** are named `tool-call-<position of the assistant message>`. An
   existing `group` on an `Item` is never overwritten. Orphan `tool`/`function` results are
   kept as standalone messages and produce a warning.
5. **Ids.** Content-hash ids look like `<section>-<12 hex>`. Collisions between auto ids are
   resolved with `-2`, `-3`... suffixes in input order. Explicit ids (doc ids, tool names,
   ids set on `Item`s) must be unique across all sections, otherwise `InputError`.
6. **Normalizer metadata.** Each item gets `position` (index in its input list); history
   items also get `turn`. These override user metadata keys with the same names.
7. **Tool token counting** = compact canonical JSON of the tool + `TOKENS_PER_TOOL` (8).
   Providers' internal tool formats are usually shorter, so this tends to over-count, which
   is the safe direction for the budget guarantee.
8. **Message token counting** follows OpenAI's cookbook (3 per message, +1 for `name`).
   Non-string fields (tool calls, content parts) are counted as canonical JSON.
9. **Tokenizer fallbacks.** If tiktoken or an HF tokenizer fails to load (e.g. offline), the
   heuristic tokenizer is used and `tokenizer.warnings` explains why; the assembler copies
   these into `report.warnings` (M2). Requesting `hf:` without the `hf` extra raises
   `MissingExtraError` instead, because that is a setup error.
10. **Heuristic** uses integer maths, `ceil(chars * 11 / 35)`, to avoid float rounding.
11. **Special tokens** in user text (e.g. `<|endoftext|>`) are counted as plain text
    (`encode_ordinary`) rather than raising.
12. **Budget validation.** Section minimums that sum to more than `available` are rejected
    when the `Budget` is created, since no allocation could satisfy them.
13. **Model presets.** `preset_budget(model)` uses the model's context window as `total`
    and reserves `min(4096, window // 8)` for output. Unknown models return `None`.
14. **tiktoken data.** tiktoken downloads its public BPE files once and caches them. Tests
    need them; CI caches them in `TIKTOKEN_CACHE_DIR`. No other network access in tests.
15. **Doctests** in `src/` run as part of `make test`, so docstring examples stay correct.
