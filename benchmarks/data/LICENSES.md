# Licenses of the committed datasets

The files in this folder are **not** under the project's MIT license. Each keeps the license of
its source. `prepare.py` rebuilds both from the sources below.

## `bfcl_v3_simple.jsonl`

- **Source:** Berkeley Function Calling Leaderboard (BFCL) v3, `BFCL_v3_simple.json` and
  `possible_answer/BFCL_v3_simple.json`, from
  [gorilla-llm/Berkeley-Function-Calling-Leaderboard](https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard)
  at revision `61fc0608cfd831fcfbbaa676ebdfef0ed963eeda`.
- **Authors:** the Gorilla team, UC Berkeley
  ([project page](https://gorilla.cs.berkeley.edu/leaderboard.html)).
- **License:** [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0), as stated
  on the dataset card.
- **Changes:** each question is joined with its possible answer on one line, and the
  single-element lists around the function and the answer are removed. Nothing else is changed.
  Tool names and schema types are converted at load time, not in the file.

## `hotpot_dev_distractor_sample.jsonl`

- **Source:** HotpotQA, distractor setting, validation split, from
  [hotpotqa/hotpot_qa](https://huggingface.co/datasets/hotpotqa/hotpot_qa) at revision
  `1908d6afbbead072334abe2965f91bd2709910ab`.
- **Authors:** Zhilin Yang, Peng Qi, Saizheng Zhang, Yoshua Bengio, William W. Cohen, Ruslan
  Salakhutdinov and Christopher D. Manning. "HotpotQA: A Dataset for Diverse, Explainable
  Multi-hop Question Answering", EMNLP 2018 ([project page](https://hotpotqa.github.io/)).
- **License:** [Creative Commons Attribution-ShareAlike 4.0
  (CC BY-SA 4.0)](https://creativecommons.org/licenses/by-sa/4.0/), as stated on the
  project page and the dataset card. This file is shared under the same license.
- **Changes:** only the first 50 questions are kept, converted from Hugging Face's columns back
  to HotpotQA's original JSON layout (`_id`, `question`, `answer`, `supporting_facts`,
  `context`); the `type` and `level` fields are left out. The text is unchanged.
