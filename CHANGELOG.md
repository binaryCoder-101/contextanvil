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
