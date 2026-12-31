# What I learned building ContextAnvil

ContextAnvil is a Python library that fits chats, documents and tools into a token budget. This post is about the
problem behind it, how it chooses, what the benchmarks say, and what I got wrong on the way.

## The bot that couldn't refund

A customer writes to the support bot of an online shop:

> It still hasn't arrived, and I don't want to wait any longer. Please refund my lamp order to my card.

I built this request as a test. It has 60 chat messages, 12 help articles and 60 tools, together 6,866 tokens. Then I
gave three methods the same limit of 2,000 tokens and sent the results to `gpt-4o-mini`.

- **Cut off** takes the newest messages, then articles and tools in their given order, until the space is full. The
  model answered: "Since your order is over 500 dollars, I need to get manager approval for the refund." The lamp cost
  89 dollars.
- **Top-k search** does the same, but takes the best matching articles first. The model answered: "I'll process your
  refund for order 7781 now. Please hold on for a moment." No refund was made.
- **ContextAnvil** got the refund tool called, with the right order number.

The first two prompts had the refund rules and the order number. What they didn't have was a single tool. Chat and
articles had used up the space, and the tools came last. So the model could only talk about a refund.

Nothing crashes when this happens, and the answer sounds polite. That makes it hard to notice.

## How it chooses

Chat, documents and tools compete for the same space. If you fill it one after the other, the last one gets what is
left. ContextAnvil lets them compete instead:

<!-- figure: steps -->

![Six steps: count, score, shorten, choose, order, report.](../assets/how-it-works.png)

Every item gets a size in tokens and a score from 0 to 1 for how well it fits the question. By default the score comes
from comparing words, with BM25, a method that search engines have used for decades. Long documents and tools also get
shorter versions. Then comes the choice: the most useful mix that fits. This is the
[knapsack problem](https://en.wikipedia.org/wiki/Knapsack_problem), a bag with limited space and things that each have a
size and a value.

At the end there is a report with every item, its score, and why it was kept, shortened or dropped. When an answer
is wrong, the report tells you whether the model had what it needed. [Concepts](../concepts.md) explains each step.

## Does it work?

I tested it with 1,080 questions and at most 2,000 tokens per prompt:

<!-- figure: accuracy -->

![Right answers with at most 2,000 tokens per prompt, for four kinds of tasks.](../assets/benchmarks.png)

- **Choosing a tool:** 93% right, with 1,418 tokens on average. Sending every tool got 94%, with 6,721 tokens.
- **Document questions:** 64%, against 53% for sending everything. Here, more text made the answers worse.
- **Long chats:** all answers right, the same as sending everything, with 40% fewer tokens.
- **All of it mixed:** 88%, against 84% for sending everything, with 83% fewer tokens.

\* Only on the 300 questions where it worked at all. [More on that below.](#an-average-can-hide-100-failed-calls)

Please read this with some care. It is one run of one small model, so 1 to 3 points are noise. Two of the four tasks use
data that I generated. The two simple methods don't look at the question when they add tools, so if your app already
searches its tools, expect a smaller gap. And for document questions alone, plain top-k search is just as good.

The [benchmark page](../benchmarks.md) has every budget and how it was measured.

## What I learned

### The simple method won

I added embeddings, a reranker, a model that shortens text (LLMLingua) and chat summaries, and measured each one. None
of them beat plain word matching. For the tool questions with 2,000 tokens, word matching got 94% and embeddings 89%.
They are also slower: the default needs 9 to 19 milliseconds for 50 documents, 80 tools and 40 messages, and
the first build with embeddings takes about two seconds.

So all of them are off by default. This may be different for your data. The questions in these tests share many words
with the right documents, and that suits word matching.

What did count was scoring the tools at all. Without it, the right answers fell from 94% to 29%.

### I blamed the wrong thing

In the first full run, ContextAnvil was behind top-k search on document questions: 59% against 64%, with 4,000 tokens.
My explanation was that it drops documents that share no word with the question. It sounded right, and I wrote it down.

Then I looked at the prompts. In all 19 cases where only top-k search was right, ContextAnvil's prompt had the documents
that were needed. Only their order was different. I had put the best ones at the start and at the end, because models
are said to overlook the middle. With the best ones first and nothing else changed, it got 64%.

Now I check what was in the prompt before I explain a wrong answer.

### An average can hide 100 failed calls

Sending every tool looks fine above, with 94%. But that average only covers calls that worked. All 100 questions
with 200 tools had failed, because OpenAI accepts at most 128 tools per request. Since then, the report lists
failed calls next to the averages, and compares two methods on the same questions.

### Usually good is not enough

Trying every mix takes too long for large prompts, so ContextAnvil is greedy: best value per token first. On some random
prompts the first version reached only 5% of the best possible value. One reason: a small, cheap item can block a big,
valuable one.

I found that by comparing it with a slow, exact solver on thousands of random prompts. With three corrections it now
reaches 99.9% on average, and never went below 87% on about 8,800 random prompts. A targeted search still finds rare
cases at 75%, and the [decisions](../decisions.md) say so.

The same kind of test guards the main promise, that the prompt fits the budget. Random chats, documents, tools and
budgets go in, and every prompt has to fit or stop with a clear error. In the benchmarks, none of 27,900 prompts was too
large.

### A summary can lose the one fact you need

Summarizing the old part of a chat sounds like an easy win. With 1,000 tokens per prompt it made the prompts 36% smaller,
and lost 14 of 100 right answers. The summary had replaced the messages with the fact that was asked for.

## When you don't need it

- Your prompts are short, and everything fits.
- You only search documents. Top-k search does that just as well.
- Your users write in a language without spaces between words, such as Chinese. Word matching doesn't work there.

It also can't do magic. With 1,000 tokens, the refund request from the beginning failed with all three methods.

ContextAnvil is an early version, and names may still change. I'm building it with the help of Claude Code.

## Try it

- **In your browser:** in the [playground](https://contextanvil.vercel.app/playground) you can move the budget and
  watch what stays and what the model answered. You don't need to sign up.
- **In your code:** `pip install contextanvil`, then follow the [Quickstart](../quickstart.md).
- **The code:** it is [on GitHub](https://github.com/binaryCoder-101/contextanvil), with every benchmark answer.

If you build agents, try it on one real prompt and read the report. If it dropped something it shouldn't have,
[tell me](https://github.com/binaryCoder-101/contextanvil/issues).
