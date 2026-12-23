# Benchmark report

- Model: `gpt-4o-mini`
- Run: 20261223T162846Z, seed 0, budgets 2,000, 4,000
- Calls: 988 (5 failed), new spend $0.2544

## Document QA

![Accuracy vs budget for doc_qa](charts/doc_qa.svg)

contextanvil matches `full` (44%) at a budget of 2,000, with 1,877 prompt tokens instead of 8,282 (77% fewer).

**Accuracy**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 44% |
| truncate | 22% | 28% |  |
| topk | 78% | 78% |  |
| contextanvil | 72% | 78% |  |
| contextanvil-relevance-order | 78% | 78% |  |
| contextanvil-all-modules | 78% | 78% |  |
| contextanvil-routed | 78% | 78% |  |

**Evidence in the prompt**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 100% |
| truncate | 11% | 33% |  |
| topk | 89% | 89% |  |
| contextanvil | 83% | 83% |  |
| contextanvil-relevance-order | 83% | 83% |  |
| contextanvil-all-modules | 83% | 83% |  |
| contextanvil-routed | 83% | 83% |  |

**Mean prompt tokens**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 8,282 |
| truncate | 1,923 | 3,582 |  |
| topk | 1,916 | 3,551 |  |
| contextanvil | 1,877 | 2,856 |  |
| contextanvil-relevance-order | 1,877 | 2,856 |  |
| contextanvil-all-modules | 1,877 | 2,856 |  |
| contextanvil-routed | 1,877 | 2,856 |  |

## Long conversation

![Accuracy vs budget for long_conversation](charts/long_conversation.svg)

contextanvil matches `full` (100%) at a budget of 2,000, with 1,873 prompt tokens instead of 3,133 (40% fewer).

**Accuracy**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 100% |
| truncate | 33% | 78% |  |
| topk | 33% | 78% |  |
| contextanvil | 100% | 100% |  |
| contextanvil-relevance-order | 100% | 100% |  |
| contextanvil-all-modules | 100% | 100% |  |
| contextanvil-routed | 100% | 100% |  |

**Evidence in the prompt**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 100% |
| truncate | 33% | 78% |  |
| topk | 33% | 78% |  |
| contextanvil | 100% | 100% |  |
| contextanvil-relevance-order | 100% | 100% |  |
| contextanvil-all-modules | 100% | 100% |  |
| contextanvil-routed | 100% | 100% |  |

**Mean prompt tokens**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 3,133 |
| truncate | 1,857 | 2,909 |  |
| topk | 1,857 | 2,909 |  |
| contextanvil | 1,873 | 2,917 |  |
| contextanvil-relevance-order | 1,873 | 2,917 |  |
| contextanvil-all-modules | 1,873 | 2,917 |  |
| contextanvil-routed | 1,873 | 2,917 |  |

## Mixed intent

![Accuracy vs budget for mixed_intent](charts/mixed_intent.svg)

contextanvil matches `full` (75%) at a budget of 2,000, with 1,826 prompt tokens instead of 10,027 (82% fewer).

**Accuracy**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 75% |
| truncate | 55% | 60% |  |
| topk | 70% | 65% |  |
| contextanvil | 90% | 90% |  |
| contextanvil-relevance-order | 85% | 85% |  |
| contextanvil-all-modules | 90% | 90% |  |
| contextanvil-routed | 95% | 90% |  |

**Evidence in the prompt**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 100% |
| truncate | 55% | 70% |  |
| topk | 70% | 75% |  |
| contextanvil | 95% | 95% |  |
| contextanvil-relevance-order | 95% | 95% |  |
| contextanvil-all-modules | 95% | 95% |  |
| contextanvil-routed | 95% | 95% |  |

**Mean prompt tokens**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 10,027 |
| truncate | 1,915 | 3,908 |  |
| topk | 1,917 | 3,914 |  |
| contextanvil | 1,826 | 2,731 |  |
| contextanvil-relevance-order | 1,826 | 2,731 |  |
| contextanvil-all-modules | 1,826 | 2,731 |  |
| contextanvil-routed | 1,571 | 2,518 |  |

## Tool selection

![Accuracy vs budget for tool_selection](charts/tool_selection.svg)

contextanvil does not reach `full` (100%) at these budgets; its best is 95% at 2,000.

**Accuracy**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 100% |
| truncate | 40% | 55% |  |
| topk | 40% | 55% |  |
| contextanvil | 95% | 95% |  |
| contextanvil-relevance-order | 85% | 85% |  |
| contextanvil-all-modules | 95% | 95% |  |
| contextanvil-routed | 95% | 95% |  |

**Evidence in the prompt**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 100% |
| truncate | 45% | 55% |  |
| topk | 45% | 55% |  |
| contextanvil | 100% | 100% |  |
| contextanvil-relevance-order | 100% | 100% |  |
| contextanvil-all-modules | 100% | 100% |  |
| contextanvil-routed | 100% | 100% |  |

**Mean prompt tokens**

| strategy | 2,000 | 4,000 | no budget |
|---|---|---|---|
| full |  |  | 6,732 |
| truncate | 1,838 | 3,319 |  |
| topk | 1,838 | 3,319 |  |
| contextanvil | 1,410 | 2,087 |  |
| contextanvil-relevance-order | 1,410 | 2,087 |  |
| contextanvil-all-modules | 1,410 | 2,087 |  |
| contextanvil-routed | 1,410 | 2,087 |  |

**Failed calls.** The tables above leave these out, so the strategies named here are measured on fewer questions.

| strategy | budget | sizes | failed | first error |
|---|---|---|---|---|
| full | no budget | 200 | 5 | litellm.BadRequestError: OpenAIException - Invalid 'tools': array too long. Expected an array with maximum length 128, but got an array with length 200 instead. |

## Ablations

**doc_qa** (accuracy / mean prompt tokens)

| strategy | 2,000 | 4,000 |
|---|---|---|
| contextanvil | 72% / 1,877 | 78% / 2,856 |
| contextanvil-relevance-order | 78% / 1,877 | 78% / 2,856 |
| contextanvil-all-modules | 78% / 1,877 | 78% / 2,856 |

**long_conversation** (accuracy / mean prompt tokens)

| strategy | 2,000 | 4,000 |
|---|---|---|
| contextanvil | 100% / 1,873 | 100% / 2,917 |
| contextanvil-relevance-order | 100% / 1,873 | 100% / 2,917 |
| contextanvil-all-modules | 100% / 1,873 | 100% / 2,917 |

**mixed_intent** (accuracy / mean prompt tokens)

| strategy | 2,000 | 4,000 |
|---|---|---|
| contextanvil | 90% / 1,826 | 90% / 2,731 |
| contextanvil-relevance-order | 85% / 1,826 | 85% / 2,731 |
| contextanvil-all-modules | 90% / 1,826 | 90% / 2,731 |

**tool_selection** (accuracy / mean prompt tokens)

| strategy | 2,000 | 4,000 |
|---|---|---|
| contextanvil | 95% / 1,410 | 95% / 2,087 |
| contextanvil-relevance-order | 85% / 1,410 | 85% / 2,087 |
| contextanvil-all-modules | 95% / 1,410 | 95% / 2,087 |

## Routing (mixed-intent suite)

**Routing decisions** at the smallest budget (2,000), one per sample

| true profile | n | right | fell back to default | misrouted |
|---|---|---|---|---|
| chitchat | 5 | 100% | 0% | 0% |
| docs | 5 | 0% | 100% | 0% |
| history | 5 | 0% | 100% | 0% |
| tools | 5 | 20% | 80% | 0% |

**What routing changed** (routed vs plain contextanvil, same samples)

| budget | tokens saved | routed accuracy | plain accuracy | misrouted | accuracy lost on misrouted |
|---|---|---|---|---|---|
| 2,000 | 14% | 95% | 90% | 0 | n/a |
| 4,000 | 8% | 90% | 90% | 0 | n/a |

## Final-recount repairs

| strategy | builds | repaired | rate |
|---|---|---|---|
| contextanvil | 152 | 0 | 0% |
| contextanvil-all-modules | 152 | 0 | 0% |
| contextanvil-relevance-order | 152 | 0 | 0% |
| contextanvil-routed | 152 | 0 | 0% |
