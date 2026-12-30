const HOUR = 60 * 60;
const REPOSITORY = "https://api.github.com/repos/binaryCoder-101/contextanvil";

/**
 * How many stars the project has on GitHub. The website's server asks for it, once an hour at most,
 * so no visitor waits for GitHub or tells it anything. Without an answer the page does without.
 */
export async function getStars(): Promise<number | undefined> {
  try {
    const answer = await fetch(REPOSITORY, {
      headers: { Accept: "application/vnd.github+json" },
      next: { revalidate: HOUR },
      signal: AbortSignal.timeout(5000),
    });
    if (!answer.ok) return undefined;
    const { stargazers_count: stars } = (await answer.json()) as { stargazers_count?: unknown };
    return typeof stars === "number" ? stars : undefined;
  } catch {
    return undefined;
  }
}
