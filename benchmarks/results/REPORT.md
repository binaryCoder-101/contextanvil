# Benchmark report

- Model: `gpt-4o-mini`
- Run: 20261223T174736Z, seed 0, budgets 2,000, 4,000, 8,000, 16,000, 32,000
- Calls: 33,480 (442 failed), new spend $3.5937

## Document QA

![Accuracy vs budget for doc_qa](charts/doc_qa.svg)

contextanvil matches `full` (53%) at a budget of 2,000, with 1,888 prompt tokens instead of 8,046 (77% fewer).

**Accuracy**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 53% |
| truncate | 38% | 46% | 49% | 53% | 53% |  |
| topk | 63% | 64% | 63% | 63% | 63% |  |
| contextanvil | 61% | 59% | 59% | 59% | 59% |  |
| contextanvil-relevance-order | 64% | 64% | 64% | 64% | 64% |  |
| contextanvil-all-modules | 61% | 59% | 59% | 59% | 59% |  |
| contextanvil-routed | 61% | 59% | 59% | 59% | 59% |  |

**Evidence in the prompt**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 100% |
| truncate | 19% | 45% | 77% | 100% | 100% |  |
| topk | 96% | 99% | 100% | 100% | 100% |  |
| contextanvil | 97% | 99% | 99% | 99% | 99% |  |
| contextanvil-relevance-order | 97% | 99% | 99% | 99% | 99% |  |
| contextanvil-all-modules | 97% | 99% | 99% | 99% | 99% |  |
| contextanvil-routed | 97% | 99% | 99% | 99% | 99% |  |

**Mean prompt tokens**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 8,046 |
| truncate | 1,906 | 3,601 | 5,985 | 8,045 | 8,046 |  |
| topk | 1,902 | 3,595 | 5,988 | 8,045 | 8,046 |  |
| contextanvil | 1,888 | 2,848 | 3,422 | 3,496 | 3,496 |  |
| contextanvil-relevance-order | 1,888 | 2,848 | 3,422 | 3,496 | 3,496 |  |
| contextanvil-all-modules | 1,888 | 2,848 | 3,422 | 3,496 | 3,496 |  |
| contextanvil-routed | 1,888 | 2,848 | 3,422 | 3,496 | 3,496 |  |

## Long conversation

![Accuracy vs budget for long_conversation](charts/long_conversation.svg)

contextanvil matches `full` (100%) at a budget of 2,000, with 1,872 prompt tokens instead of 3,135 (40% fewer).

**Accuracy**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 100% |
| truncate | 33% | 82% | 100% | 100% | 100% |  |
| topk | 33% | 82% | 100% | 100% | 100% |  |
| contextanvil | 100% | 100% | 100% | 100% | 100% |  |
| contextanvil-relevance-order | 100% | 100% | 100% | 100% | 100% |  |
| contextanvil-all-modules | 100% | 100% | 100% | 100% | 100% |  |
| contextanvil-routed | 100% | 100% | 100% | 100% | 100% |  |

**Evidence in the prompt**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 100% |
| truncate | 33% | 82% | 100% | 100% | 100% |  |
| topk | 33% | 82% | 100% | 100% | 100% |  |
| contextanvil | 100% | 100% | 100% | 100% | 100% |  |
| contextanvil-relevance-order | 100% | 100% | 100% | 100% | 100% |  |
| contextanvil-all-modules | 100% | 100% | 100% | 100% | 100% |  |
| contextanvil-routed | 100% | 100% | 100% | 100% | 100% |  |

**Mean prompt tokens**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 3,135 |
| truncate | 1,856 | 2,914 | 3,135 | 3,135 | 3,135 |  |
| topk | 1,856 | 2,914 | 3,135 | 3,135 | 3,135 |  |
| contextanvil | 1,872 | 2,915 | 3,135 | 3,135 | 3,135 |  |
| contextanvil-relevance-order | 1,872 | 2,915 | 3,135 | 3,135 | 3,135 |  |
| contextanvil-all-modules | 1,872 | 2,915 | 3,135 | 3,135 | 3,135 |  |
| contextanvil-routed | 1,872 | 2,915 | 3,135 | 3,135 | 3,135 |  |

## Mixed intent

![Accuracy vs budget for mixed_intent](charts/mixed_intent.svg)

contextanvil matches `full` (84%) at a budget of 2,000, with 1,753 prompt tokens instead of 10,128 (83% fewer).

**Accuracy**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 84% |
| truncate | 60% | 65% | 79% | 84% | 84% |  |
| topk | 66% | 65% | 79% | 84% | 84% |  |
| contextanvil | 88% | 88% | 88% | 88% | 88% |  |
| contextanvil-relevance-order | 88% | 88% | 88% | 88% | 88% |  |
| contextanvil-all-modules | 88% | 88% | 88% | 88% | 88% |  |
| contextanvil-routed | 88% | 88% | 88% | 88% | 88% |  |

**Evidence in the prompt**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 100% |
| truncate | 54% | 71% | 95% | 100% | 100% |  |
| topk | 69% | 75% | 95% | 100% | 100% |  |
| contextanvil | 95% | 99% | 99% | 99% | 99% |  |
| contextanvil-relevance-order | 95% | 99% | 99% | 99% | 99% |  |
| contextanvil-all-modules | 95% | 99% | 99% | 99% | 99% |  |
| contextanvil-routed | 95% | 99% | 99% | 99% | 99% |  |

**Mean prompt tokens**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 10,128 |
| truncate | 1,907 | 3,894 | 7,932 | 10,128 | 10,128 |  |
| topk | 1,919 | 3,894 | 7,932 | 10,128 | 10,128 |  |
| contextanvil | 1,753 | 2,617 | 2,813 | 2,813 | 2,813 |  |
| contextanvil-relevance-order | 1,753 | 2,617 | 2,813 | 2,813 | 2,813 |  |
| contextanvil-all-modules | 1,753 | 2,617 | 2,813 | 2,813 | 2,813 |  |
| contextanvil-routed | 1,574 | 2,464 | 2,655 | 2,655 | 2,655 |  |

## Tool selection

![Accuracy vs budget for tool_selection](charts/tool_selection.svg)

contextanvil matches `full` (94%) at a budget of 2,000, with 1,267 prompt tokens instead of 6,721 (81% fewer). Compared on the 300 questions where `full` ran; it failed on the other 100 (see the failed calls below), so the tables' averages for `full` cover fewer questions.

**Accuracy**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 94% |
| truncate | 38% | 52% | 70% | 91% | 94% |  |
| topk | 38% | 52% | 70% | 91% | 94% |  |
| contextanvil | 93% | 94% | 93% | 93% | 93% |  |
| contextanvil-relevance-order | 93% | 94% | 94% | 94% | 94% |  |
| contextanvil-all-modules | 93% | 94% | 93% | 93% | 93% |  |
| contextanvil-routed | 93% | 94% | 93% | 93% | 93% |  |

**Evidence in the prompt**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 100% |
| truncate | 40% | 54% | 74% | 97% | 100% |  |
| topk | 40% | 54% | 74% | 97% | 100% |  |
| contextanvil | 99% | 99% | 99% | 99% | 99% |  |
| contextanvil-relevance-order | 99% | 99% | 99% | 99% | 99% |  |
| contextanvil-all-modules | 99% | 99% | 99% | 99% | 99% |  |
| contextanvil-routed | 99% | 99% | 99% | 99% | 99% |  |

**Mean prompt tokens**

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | no budget |
|---|---|---|---|---|---|---|
| full |  |  |  |  |  | 6,721 |
| truncate | 1,817 | 3,316 | 5,901 | 7,533 | 6,721 |  |
| topk | 1,817 | 3,316 | 5,901 | 7,533 | 6,721 |  |
| contextanvil | 1,418 | 2,116 | 2,691 | 2,805 | 2,805 |  |
| contextanvil-relevance-order | 1,418 | 2,116 | 2,691 | 2,805 | 2,805 |  |
| contextanvil-all-modules | 1,418 | 2,116 | 2,691 | 2,805 | 2,805 |  |
| contextanvil-routed | 1,418 | 2,116 | 2,691 | 2,805 | 2,805 |  |

**Failed calls.** The tables above leave these out, so the strategies named here are measured on fewer questions.

| strategy | budget | sizes | failed | first error |
|---|---|---|---|---|
| full | no budget | 200 | 100 | litellm.BadRequestError: OpenAIException - Invalid 'tools': array too long. Expected an array with maximum length 128, but got an array with length 200 instead. |
| topk | 16,000 | 200 | 71 | litellm.BadRequestError: OpenAIException - Invalid 'tools': array too long. Expected an array with maximum length 128, but got an array with length 131 instead. |
| topk | 32,000 | 200 | 100 | litellm.BadRequestError: OpenAIException - Invalid 'tools': array too long. Expected an array with maximum length 128, but got an array with length 200 instead. |
| truncate | 16,000 | 200 | 71 | litellm.BadRequestError: OpenAIException - Invalid 'tools': array too long. Expected an array with maximum length 128, but got an array with length 131 instead. |
| truncate | 32,000 | 200 | 100 | litellm.BadRequestError: OpenAIException - Invalid 'tools': array too long. Expected an array with maximum length 128, but got an array with length 200 instead. |

## Ablations

**doc_qa** (accuracy / mean prompt tokens)

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 |
|---|---|---|---|---|---|
| contextanvil | 61% / 1,888 | 59% / 2,848 | 59% / 3,422 | 59% / 3,496 | 59% / 3,496 |
| contextanvil-relevance-order | 64% / 1,888 | 64% / 2,848 | 64% / 3,422 | 64% / 3,496 | 64% / 3,496 |
| contextanvil-all-modules | 61% / 1,888 | 59% / 2,848 | 59% / 3,422 | 59% / 3,496 | 59% / 3,496 |

**long_conversation** (accuracy / mean prompt tokens)

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 |
|---|---|---|---|---|---|
| contextanvil | 100% / 1,872 | 100% / 2,915 | 100% / 3,135 | 100% / 3,135 | 100% / 3,135 |
| contextanvil-relevance-order | 100% / 1,872 | 100% / 2,915 | 100% / 3,135 | 100% / 3,135 | 100% / 3,135 |
| contextanvil-all-modules | 100% / 1,872 | 100% / 2,915 | 100% / 3,135 | 100% / 3,135 | 100% / 3,135 |

**mixed_intent** (accuracy / mean prompt tokens)

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 |
|---|---|---|---|---|---|
| contextanvil | 88% / 1,753 | 88% / 2,617 | 88% / 2,813 | 88% / 2,813 | 88% / 2,813 |
| contextanvil-relevance-order | 88% / 1,753 | 88% / 2,617 | 88% / 2,813 | 88% / 2,813 | 88% / 2,813 |
| contextanvil-all-modules | 88% / 1,753 | 88% / 2,617 | 88% / 2,813 | 88% / 2,813 | 88% / 2,813 |

**tool_selection** (accuracy / mean prompt tokens)

| strategy | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 |
|---|---|---|---|---|---|
| contextanvil | 93% / 1,418 | 94% / 2,116 | 93% / 2,691 | 93% / 2,805 | 93% / 2,805 |
| contextanvil-relevance-order | 93% / 1,418 | 94% / 2,116 | 94% / 2,691 | 94% / 2,805 | 94% / 2,805 |
| contextanvil-all-modules | 93% / 1,418 | 94% / 2,116 | 93% / 2,691 | 93% / 2,805 | 93% / 2,805 |

## Routing (mixed-intent suite)

**Routing decisions** at the smallest budget (2,000), one per sample

| true profile | n | right | fell back to default | misrouted |
|---|---|---|---|---|
| chitchat | 20 | 90% | 10% | 0% |
| docs | 20 | 0% | 100% | 0% |
| history | 20 | 0% | 100% | 0% |
| tools | 20 | 20% | 80% | 0% |

**What routing changed** (routed vs plain contextanvil, same samples)

| budget | tokens saved | routed accuracy | plain accuracy | misrouted | accuracy lost on misrouted |
|---|---|---|---|---|---|
| 2,000 | 10% | 88% | 88% | 0 | n/a |
| 4,000 | 6% | 88% | 88% | 0 | n/a |
| 8,000 | 6% | 88% | 88% | 0 | n/a |
| 16,000 | 6% | 88% | 88% | 0 | n/a |
| 32,000 | 6% | 88% | 88% | 0 | n/a |

## Final-recount repairs

| strategy | builds | repaired | rate |
|---|---|---|---|
| contextanvil | 5,400 | 0 | 0% |
| contextanvil-all-modules | 5,400 | 0 | 0% |
| contextanvil-relevance-order | 5,400 | 0 | 0% |
| contextanvil-routed | 5,400 | 0 | 0% |
