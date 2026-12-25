# Benchmark report

- Model: `gpt-4o-mini`
- Run: 20261225T151641Z, seed 0, budgets 1,000, 2,000, 4,000
- Calls: 7,200 (0 failed), new spend $0.7827

## Document QA

![Accuracy vs budget for doc_qa](charts/doc_qa.svg)

No `full` results.

**Accuracy**

| strategy | 1,000 | 2,000 | 4,000 | no budget |
|---|---|---|---|---|
| topk | 54% | 65% | 63% |  |
| contextanvil | 59% | 62% | 65% |  |
| contextanvil-no-compression | 58% | 62% | 62% |  |
| contextanvil-no-tools-retrieval | 59% | 62% | 65% |  |
| contextanvil-embedding | 58% | 59% | 57% |  |
| contextanvil-reranker | 56% | 61% | 59% |  |
| contextanvil-llmlingua | 56% | 61% | 64% |  |
| contextanvil-summary | 59% | 62% | 65% |  |

**Evidence in the prompt**

| strategy | 1,000 | 2,000 | 4,000 | no budget |
|---|---|---|---|---|
| topk | 65% | 96% | 99% |  |
| contextanvil | 69% | 96% | 99% |  |
| contextanvil-no-compression | 71% | 96% | 99% |  |
| contextanvil-no-tools-retrieval | 69% | 96% | 99% |  |
| contextanvil-embedding | 81% | 95% | 100% |  |
| contextanvil-reranker | 75% | 98% | 100% |  |
| contextanvil-llmlingua | 36% | 81% | 99% |  |
| contextanvil-summary | 69% | 96% | 99% |  |

**Mean prompt tokens**

| strategy | 1,000 | 2,000 | 4,000 | no budget |
|---|---|---|---|---|
| topk | 914 | 1,907 | 3,886 |  |
| contextanvil | 990 | 1,963 | 3,521 |  |
| contextanvil-no-compression | 968 | 1,935 | 3,481 |  |
| contextanvil-no-tools-retrieval | 990 | 1,963 | 3,521 |  |
| contextanvil-embedding | 993 | 1,989 | 3,915 |  |
| contextanvil-reranker | 992 | 1,991 | 3,988 |  |
| contextanvil-llmlingua | 990 | 1,965 | 3,518 |  |
| contextanvil-summary | 990 | 1,963 | 3,521 |  |

## Long conversation

![Accuracy vs budget for long_conversation](charts/long_conversation.svg)

No `full` results.

**Accuracy**

| strategy | 1,000 | 2,000 | 4,000 | no budget |
|---|---|---|---|---|
| topk | 0% | 0% | 47% |  |
| contextanvil | 100% | 100% | 100% |  |
| contextanvil-no-compression | 100% | 100% | 100% |  |
| contextanvil-no-tools-retrieval | 100% | 100% | 100% |  |
| contextanvil-embedding | 100% | 100% | 100% |  |
| contextanvil-reranker | 100% | 100% | 100% |  |
| contextanvil-llmlingua | 100% | 100% | 100% |  |
| contextanvil-summary | 86% | 100% | 100% |  |

**Evidence in the prompt**

| strategy | 1,000 | 2,000 | 4,000 | no budget |
|---|---|---|---|---|
| topk | 0% | 0% | 47% |  |
| contextanvil | 100% | 100% | 100% |  |
| contextanvil-no-compression | 100% | 100% | 100% |  |
| contextanvil-no-tools-retrieval | 100% | 100% | 100% |  |
| contextanvil-embedding | 100% | 100% | 100% |  |
| contextanvil-reranker | 100% | 100% | 100% |  |
| contextanvil-llmlingua | 100% | 100% | 100% |  |
| contextanvil-summary | 0% | 100% | 100% |  |

**Mean prompt tokens**

| strategy | 1,000 | 2,000 | 4,000 | no budget |
|---|---|---|---|---|
| topk | 973 | 1,971 | 3,975 |  |
| contextanvil | 996 | 1,996 | 3,977 |  |
| contextanvil-no-compression | 996 | 1,996 | 3,977 |  |
| contextanvil-no-tools-retrieval | 996 | 1,996 | 3,977 |  |
| contextanvil-embedding | 996 | 1,996 | 3,983 |  |
| contextanvil-reranker | 996 | 1,996 | 3,983 |  |
| contextanvil-llmlingua | 996 | 1,996 | 3,977 |  |
| contextanvil-summary | 634 | 1,996 | 3,977 |  |

## Tool selection

![Accuracy vs budget for tool_selection](charts/tool_selection.svg)

No `full` results.

**Accuracy**

| strategy | 1,000 | 2,000 | 4,000 | no budget |
|---|---|---|---|---|
| topk | 8% | 19% | 31% |  |
| contextanvil | 92% | 94% | 94% |  |
| contextanvil-no-compression | 93% | 93% | 92% |  |
| contextanvil-no-tools-retrieval | 18% | 29% | 51% |  |
| contextanvil-embedding | 85% | 89% | 91% |  |
| contextanvil-reranker | 85% | 89% | 91% |  |
| contextanvil-llmlingua | 92% | 94% | 94% |  |
| contextanvil-summary | 92% | 94% | 94% |  |

**Evidence in the prompt**

| strategy | 1,000 | 2,000 | 4,000 | no budget |
|---|---|---|---|---|
| topk | 9% | 22% | 34% |  |
| contextanvil | 99% | 99% | 99% |  |
| contextanvil-no-compression | 99% | 99% | 99% |  |
| contextanvil-no-tools-retrieval | 19% | 36% | 59% |  |
| contextanvil-embedding | 99% | 100% | 100% |  |
| contextanvil-reranker | 99% | 100% | 100% |  |
| contextanvil-llmlingua | 99% | 99% | 99% |  |
| contextanvil-summary | 99% | 99% | 99% |  |

**Mean prompt tokens**

| strategy | 1,000 | 2,000 | 4,000 | no budget |
|---|---|---|---|---|
| topk | 937 | 1,941 | 3,939 |  |
| contextanvil | 952 | 1,747 | 2,801 |  |
| contextanvil-no-compression | 924 | 1,721 | 2,786 |  |
| contextanvil-no-tools-retrieval | 995 | 1,995 | 3,995 |  |
| contextanvil-embedding | 992 | 1,991 | 3,991 |  |
| contextanvil-reranker | 992 | 1,991 | 3,991 |  |
| contextanvil-llmlingua | 952 | 1,747 | 2,801 |  |
| contextanvil-summary | 952 | 1,747 | 2,801 |  |

## Ablations

**doc_qa** (accuracy / mean prompt tokens)

| strategy | 1,000 | 2,000 | 4,000 |
|---|---|---|---|
| contextanvil | 59% / 990 | 62% / 1,963 | 65% / 3,521 |
| contextanvil-no-compression | 58% / 968 | 62% / 1,935 | 62% / 3,481 |
| contextanvil-no-tools-retrieval | 59% / 990 | 62% / 1,963 | 65% / 3,521 |
| contextanvil-embedding | 58% / 993 | 59% / 1,989 | 57% / 3,915 |
| contextanvil-reranker | 56% / 992 | 61% / 1,991 | 59% / 3,988 |
| contextanvil-llmlingua | 56% / 990 | 61% / 1,965 | 64% / 3,518 |
| contextanvil-summary | 59% / 990 | 62% / 1,963 | 65% / 3,521 |

**long_conversation** (accuracy / mean prompt tokens)

| strategy | 1,000 | 2,000 | 4,000 |
|---|---|---|---|
| contextanvil | 100% / 996 | 100% / 1,996 | 100% / 3,977 |
| contextanvil-no-compression | 100% / 996 | 100% / 1,996 | 100% / 3,977 |
| contextanvil-no-tools-retrieval | 100% / 996 | 100% / 1,996 | 100% / 3,977 |
| contextanvil-embedding | 100% / 996 | 100% / 1,996 | 100% / 3,983 |
| contextanvil-reranker | 100% / 996 | 100% / 1,996 | 100% / 3,983 |
| contextanvil-llmlingua | 100% / 996 | 100% / 1,996 | 100% / 3,977 |
| contextanvil-summary | 86% / 634 | 100% / 1,996 | 100% / 3,977 |

**tool_selection** (accuracy / mean prompt tokens)

| strategy | 1,000 | 2,000 | 4,000 |
|---|---|---|---|
| contextanvil | 92% / 952 | 94% / 1,747 | 94% / 2,801 |
| contextanvil-no-compression | 93% / 924 | 93% / 1,721 | 92% / 2,786 |
| contextanvil-no-tools-retrieval | 18% / 995 | 29% / 1,995 | 51% / 3,995 |
| contextanvil-embedding | 85% / 992 | 89% / 1,991 | 91% / 3,991 |
| contextanvil-reranker | 85% / 992 | 89% / 1,991 | 91% / 3,991 |
| contextanvil-llmlingua | 92% / 952 | 94% / 1,747 | 94% / 2,801 |
| contextanvil-summary | 92% / 952 | 94% / 1,747 | 94% / 2,801 |

## Final-recount repairs

| strategy | builds | repaired | rate |
|---|---|---|---|
| contextanvil | 900 | 0 | 0% |
| contextanvil-embedding | 900 | 0 | 0% |
| contextanvil-llmlingua | 900 | 0 | 0% |
| contextanvil-no-compression | 900 | 0 | 0% |
| contextanvil-no-tools-retrieval | 900 | 0 | 0% |
| contextanvil-reranker | 900 | 0 | 0% |
| contextanvil-summary | 900 | 0 | 0% |
