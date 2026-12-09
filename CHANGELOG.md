# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Milestone 0: repository scaffold, packaging, tooling and CI.
- Milestone 1: data model (`Item`, `Section`, `Variant`, `VariantKind`), `Budget` and
  `SectionLimit`, error types, basic `AssemblerConfig` with YAML/dict loading, config
  hashing and model presets.
- Tokenizers: tiktoken (OpenAI models), Hugging Face (`hf:<repo>`, extra `hf`) and a
  heuristic fallback, with a shared LRU cache and documented overhead constants.
- Input normalization for every input shape, including tool-call/result pairing.
- Milestone 2: `Assembler.build()` / `abuild()` / `from_config()` end to end, returning
  OpenAI-format messages, selected tools and a `Report` (`to_dict`, `to_json`, `summary`).
- Heuristic scorers: `RecencyScorer`, BM25 `LexicalScorer`, lexical `ToolScorer` with
  `always_include`, and `CompositeScorer` with per-section weights and failure fallbacks.
- Compressors: head-and-tail `TruncateCompressor` for docs and `ToolMinifyCompressor`.
- Greedy allocator (hull steps, re-planning, seeding, local search) and an exact DP solver.
- Ordering policies `cache_friendly` (lost-in-the-middle doc placement) and `relevance`.
- Exact recount after rendering, so the prompt never exceeds the budget.
- Property tests (Hypothesis) and performance tests (pytest-benchmark).
- Examples `01_quickstart.py` and `02_support_bot.py` (offline).
