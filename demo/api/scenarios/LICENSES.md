# Where the scenarios come from

`support-bot.yaml` and `long-chat.yaml` were written for this project. The shop, the family and
everything else in them are invented. They are under the project's MIT license.

The other two contain public benchmark data and keep its license. `demo/api/build_scenarios.py`
builds them from the files in `benchmarks/data/`, where
[LICENSES.md](../../../benchmarks/data/LICENSES.md) has the exact sources and revisions.

## `many-tools-agent.yaml`

- **Source:** Berkeley Function Calling Leaderboard (BFCL) v3, by the Gorilla team, UC Berkeley:
  the question `simple_85`, its tool, and 119 tools of other questions.
- **License:** [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0).
- **Changes:** the tools of several questions are combined and shuffled, dots in tool names are
  replaced by underscores, and the types are written as in JSON Schema. The system prompt is ours.

## `research-qa.yaml`

- **Source:** HotpotQA, distractor setting, by Yang et al. (EMNLP 2018): the question
  `5a8ef2a75542995a26add583`, its 10 passages, and 30 passages of other questions. The passages
  are from Wikipedia.
- **License:** [Creative Commons Attribution-ShareAlike 4.0
  (CC BY-SA 4.0)](https://creativecommons.org/licenses/by-sa/4.0/). This file is shared under the
  same license.
- **Changes:** the passages are combined and shuffled. The system prompt is ours.
