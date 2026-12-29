# Demo website

The website of the demo: a playground for ContextAnvil, the benchmark results, and an explanation of
how the library works. Built with Next.js, TypeScript and Tailwind CSS. It needs the
[demo API](../api/README.md) for the playground; the other pages work without it.

## Run it

You need Node 22 or newer, and the demo API on port 8000 (`make demo-api` in the main folder).

```bash
npm ci             # once: installs the packages
npm run dev        # http://localhost:3000, updates while you edit
npm run build && npm run start   # the finished site, as visitors get it
```

The address of the API is `NEXT_PUBLIC_API_BASE_URL`; without it, `http://localhost:8000` is used.
It becomes part of the site at build time and everybody can read it, so it must not be a secret. To
change it, copy `.env.example` to `.env.local`. The API must allow the site's address in its own
`ALLOWED_ORIGINS`.

## Where things are

| Path                     | What it holds                                                                                                                                                                                                                                                                                                                                                                                                                   |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `app/`                   | One folder per page: `/`, `/playground`, `/benchmarks`, `/how-it-works`                                                                                                                                                                                                                                                                                                                                                         |
| `components/*.tsx`       | What all pages share: header, footer, the sparks behind the page (`backdrop.tsx`, `spark-layer.tsx`), the hexagons (`honeycomb.tsx`), the lines beside the content with the running spark (`guide.tsx`), parts that come in while scrolling (`reveal.tsx`), numbers that count up (`count-to.tsx`), section labels (`eyebrow.tsx`), window frames around demos (`window-bar.tsx`) and the top of inner pages (`page-intro.tsx`) |
| `components/playground/` | The playground. `playground.tsx` holds its state. `use-report.ts` gets the report for a budget: all slider positions are loaded at once, so nothing waits while it moves. `budget-panel.tsx` is the slider with the context window                                                                                                                                                                                              |
| `components/ui/`         | Building blocks from [shadcn/ui](https://ui.shadcn.com), lightly changed                                                                                                                                                                                                                                                                                                                                                        |
| `lib/`                   | Everything without a user interface: API client, budget steps, sorting into columns, diff                                                                                                                                                                                                                                                                                                                                       |
| `lib/api-types.ts`       | Made from the API's description by `npm run types`. Do not edit                                                                                                                                                                                                                                                                                                                                                                 |
| `components/start/`      | The start page. `press.tsx` is the budget to drag, `forge.tsx` shows the six steps, `flow.tsx` is the diagram, `limits.tsx` lists what is not solved yet, `press-canvas.ts` draws the sticks, and `block-canvas.ts` moves the pieces of the six steps                                                                                                                                                                           |
| `lib/hero.json`          | The recorded runs and answers on the start page, written by `node scripts/make-hero.mjs`                                                                                                                                                                                                                                                                                                                                        |
| `scripts/`               | `readme-images.mjs` draws the pictures of the main README, `record-demo.mjs` records its moving demo. Run them again when the start page or the benchmark results change                                                                                                                                                                                                                                                        |
| `lib/forge.ts`           | What the moving parts share: the colors of hot metal, sparks, the blow that the hexagons answer to, and whether the visitor has paused the page                                                                                                                                                                                                                                                                                 |
| `lib/honeycomb.ts`       | Where the hexagons are, which of them light up, and how they cool down                                                                                                                                                                                                                                                                                                                                                          |
| `lib/guide.ts`           | How the spark on the guide line catches up with the page                                                                                                                                                                                                                                                                                                                                                                        |
| `lib/burst.ts`           | The way of the sparks that fly off a blow                                                                                                                                                                                                                                                                                                                                                                                       |
| `public/data/`           | The benchmark results, copied from `benchmarks/results/` before each build                                                                                                                                                                                                                                                                                                                                                      |

## Checks

```bash
npm run lint       # ESLint and Prettier
npm run typecheck  # TypeScript
npm test           # units and components, with a pretend API
npm run e2e        # a real browser on the built site, with the real API and no key
```

The first `npm run e2e` needs a browser: `npx playwright install --with-deps chromium`.

After a change in the API: `make demo-openapi` in the main folder, then `npm run types` here.

## Lighthouse

Measured on 2026-12-28 with Lighthouse 13.9.1 against the built site and a local API. The goals were
at least 90 for performance and 95 for accessibility.

| Page                    | Performance | Accessibility | Best practices | SEO |
| ----------------------- | ----------- | ------------- | -------------- | --- |
| `/` (desktop)           | 100         | 100           | 100            | 100 |
| `/playground` (desktop) | 100         | 100           | 100            | 100 |

Three runs each, all with the same result. `/benchmarks` and `/how-it-works` have 100 for accessibility.
On a simulated phone, `/` and `/playground` have 100 for performance and accessibility. Lighthouse sees
the dark theme; axe, the checker inside it, also finds no problem on any page in the light one.

Scores on the real site will be lower, because a local server answers without any delay.
