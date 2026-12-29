import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createElement } from "react";
import { assembled, fakeApi, json, swept } from "./helpers";

// Providers keeps one cache for the whole browser; every test needs an empty one.
beforeEach(() => vi.resetModules());
async function open() {
  const { Playground } = await import("@/components/playground/playground");
  const { Providers } = await import("@/components/playground/providers");
  const { render } = await import("@testing-library/react");
  return render(createElement(Providers, null, createElement(Playground)));
}

const column = (name: string) => screen.getByRole("region", { name });

describe("playground", () => {
  it("shows the decisions and all four answers", async () => {
    fakeApi();
    await open();
    expect(await screen.findByTestId("totals")).toHaveTextContent("90 to 60");
    expect(within(column("Kept")).getAllByRole("listitem")).toHaveLength(3);
    expect(within(column("Compressed")).getByText("refunds")).toBeVisible();
    expect(within(column("Dropped")).getByText("hours")).toBeVisible();
    const own = await screen.findByRole("article", { name: "ContextAnvil" });
    expect(own).toHaveTextContent("Correct");
    expect(own).toHaveTextContent("60 tokens, $0.30 per 1,000 requests, 1.4 s");
    expect(screen.getByRole("article", { name: "Cut off" })).toHaveTextContent("Wrong");
    expect(screen.getByText('issue_refund(order: "7781")')).toBeVisible();
  });

  const hoursAbove = (limit: number) => (budget: number) =>
    assembled(budget > limit ? "full" : "dropped").report;
  const budgets = (calls: { body: unknown }[]) =>
    calls.map((c) => (c.body as { budget: number }).budget);

  it("follows every step of the slider at once, without asking again", async () => {
    const api = fakeApi({ "/assemble/sweep": () => json(swept(hoursAbove(2100))) });
    await open();
    await screen.findByText(/contextanvil at 2000/);
    await waitFor(() => expect(api.to("/assemble/sweep")).toHaveLength(1));
    const slider = screen.getByRole("slider", { name: "Token budget" });
    expect(slider).toHaveAttribute("aria-valuetext", "2,000 tokens");
    const asked = api.calls.length;

    // Nothing here waits: what a key changes has to be there right after it.
    act(() => slider.focus());
    for (const [key, budget, hours, step] of [
      ["ArrowRight", "2,100", "Dropped", 2000],
      ["ArrowRight", "2,200", "Kept", 2000],
      ["End", "32,000", "Kept", 4000],
      ["Home", "1,000", "Dropped", 1000],
    ] as const) {
      fireEvent.keyDown(slider, { key });
      expect(slider).toHaveAttribute("aria-valuetext", `${budget} tokens`);
      expect(screen.getByRole("img", { name: `60 of ${budget} tokens are used` })).toBeVisible();
      expect(within(column(hours)).getByText("hours")).toBeInTheDocument();
      expect(screen.getByText(`contextanvil at ${step}`)).toBeInTheDocument();
    }
    expect(api.calls).toHaveLength(asked);
  });

  it("asks for single budgets if it cannot have all, once after the slider rests", async () => {
    const api = fakeApi({
      "/assemble/sweep": () => json({ detail: "Too many requests." }, { status: 429 }),
      "/assemble": (_, body) =>
        json(assembled((body as { budget: number }).budget > 2000 ? "full" : "dropped")),
    });
    await open();
    await screen.findByTestId("totals");
    const slider = screen.getByRole("slider", { name: "Token budget" });
    slider.focus();
    await userEvent.keyboard("{ArrowRight}{ArrowRight}{ArrowRight}");
    expect(slider).toHaveAttribute("aria-valuetext", "2,300 tokens");
    await waitFor(() => expect(within(column("Kept")).getByText("hours")).toBeVisible());
    expect(budgets(api.to("/assemble"))).toEqual([2000, 2300]);

    await userEvent.keyboard("{ArrowLeft}{ArrowLeft}{ArrowLeft}");
    await waitFor(() => expect(within(column("Dropped")).getByText("hours")).toBeVisible());
    expect(api.to("/assemble")).toHaveLength(2);
    expect(screen.queryByText("Too many requests.")).toBeNull(); // it still works, so no message
  });

  it("asks for a typed budget between two positions of the slider", async () => {
    const api = fakeApi({
      "/assemble": (_, body) =>
        json(assembled((body as { budget: number }).budget === 3210 ? "full" : "dropped")),
    });
    await open();
    await screen.findByTestId("totals");
    const field = await screen.findByRole("spinbutton", { name: "Token budget" });
    fireEvent.change(field, { target: { value: "3210" } });
    await waitFor(() => expect(within(column("Kept")).getByText("hours")).toBeVisible());
    expect(budgets(api.to("/assemble")).at(-1)).toBe(3210);
  });

  it("takes a typed budget and corrects one that is out of range", async () => {
    fakeApi();
    await open();
    const field = await screen.findByRole("spinbutton", { name: "Token budget" });
    const slider = screen.getByRole("slider");
    await userEvent.clear(field);
    await userEvent.type(field, "3210");
    expect(slider).toHaveAttribute("aria-valuetext", "3,210 tokens");
    await userEvent.clear(field);
    await userEvent.type(field, "99999{Enter}");
    expect(field).toHaveValue("32,000");
    expect(slider).toHaveAttribute("aria-valuetext", "32,000 tokens");

    // It is a text field, so everything a number field does by itself has to be checked.
    await userEvent.clear(field);
    await userEvent.type(field, "4,000{ArrowUp}{ArrowUp}{ArrowDown}");
    expect(field).toHaveValue("4,050");
    expect(field).toHaveAttribute("aria-valuenow", "4050");
    await userEvent.clear(field);
    await userEvent.type(field, "many{Enter}");
    expect(field).toHaveValue("4,050");
  });

  it("filters by section and sends the options", async () => {
    const api = fakeApi();
    await open();
    await screen.findByTestId("totals");
    const filter = within(screen.getByRole("group", { name: "Show only" })).getAllByRole("button");
    for (const button of filter) expect(button.querySelector("svg")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Documents" }));
    expect(within(column("Kept")).queryAllByRole("listitem")).toHaveLength(0);
    expect(within(column("Dropped")).getAllByRole("listitem")).toHaveLength(1);
    await userEvent.click(screen.getByRole("switch", { name: "Shorten items", hidden: true }));
    await waitFor(() => {
      for (const path of ["/assemble", "/assemble/sweep"])
        expect(api.to(path).at(-1)?.body).toMatchObject({ toggles: { compression: false } });
    });
    // The answers were computed with the default options, and must not seem to follow a change.
    expect(screen.getByText("computed with the default options")).toBeVisible();
  });

  it("shows the first twelve cards of a long list, all of them, and twelve again", async () => {
    const answer = assembled();
    const kept = answer.report.decisions.find((d) => d.decision === "full");
    for (let i = 0; i < 20 && kept; i++)
      answer.report.decisions.push({ ...kept, item_id: `doc-${i}`, section: "docs" });
    fakeApi({
      "/assemble": () => json(answer),
      "/assemble/sweep": () => json(swept(() => answer.report)),
    });
    await open();
    await screen.findByTestId("totals");
    const cards = () => within(column("Kept")).getAllByRole("listitem").length;
    expect(cards()).toBe(12);
    await userEvent.click(screen.getByRole("button", { name: "Show 11 more" }));
    expect(cards()).toBe(23);
    await userEvent.click(screen.getByRole("button", { name: "Show fewer" }));
    expect(cards()).toBe(12);
    expect(within(column("Dropped")).queryByRole("button", { name: /^Show/ })).toBeNull();
  });

  it("shows what was cut from a document", async () => {
    fakeApi();
    await open();
    await userEvent.click(await screen.findByRole("button", { name: /refunds/ }));
    const sheet = await screen.findByRole("dialog", { name: "refunds" });
    expect(within(sheet).getByText("reason for refunds")).toBeVisible();
    await waitFor(() =>
      expect(sheet.querySelector("del")).toHaveTextContent("five days and go back"),
    );
    expect(sheet.querySelector("ins")).toHaveTextContent("[...]");
  });

  it("says that the server is waking up, but only if it is slow", async () => {
    let wake = () => {};
    fakeApi({
      "/health": () =>
        new Promise(
          (resolve) =>
            (wake = () => resolve(json({ status: "ok", version: "0", models_loaded: true }))),
        ),
    });
    await open();
    expect(screen.queryByText(/Waking up/)).toBeNull();
    expect(await screen.findByText(/Waking up/, undefined, { timeout: 3000 })).toBeVisible();
    wake();
    await screen.findByTestId("totals");
    expect(screen.queryByText(/Waking up/)).toBeNull();
  });

  it("shows an error in place and as a message, and tries again", async () => {
    let broken = true;
    fakeApi({
      "/assemble/sweep": () => json({ decisions: [], builds: [] }), // all budgets are too small
      "/assemble": () =>
        broken ? json({ detail: "Budget too small." }, { status: 422 }) : json(assembled()),
    });
    await open();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Budget too small.");
    expect(screen.getAllByText("Budget too small.").length).toBeGreaterThan(1);
    broken = false;
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByTestId("totals")).toBeVisible();
  });
});

describe("your own prompt", () => {
  const stream = (...events: object[]) =>
    new Response(events.map((e) => `data: ${JSON.stringify(e)}\r\n\r\n`).join(""), {
      headers: { "Content-Type": "text/event-stream" },
    });

  async function buildOwn() {
    await screen.findByTestId("totals");
    fireEvent.click(screen.getByRole("button", { name: "Paste your own", hidden: true }));
    await userEvent.click(await screen.findByRole("button", { name: "Build this prompt" }));
    expect(screen.getByRole("alert")).toHaveTextContent("the question is missing");
    await userEvent.type(screen.getByRole("textbox", { name: "Question" }), "Why?");
    await userEvent.click(screen.getByRole("button", { name: "Build this prompt" }));
    return screen.findByRole("button", { name: "Run live", hidden: true });
  }

  it("is built, and answered live with the visitor's key", async () => {
    const api = fakeApi({
      "/answers/live": () =>
        stream(
          { strategy: "contextanvil", delta: "Be" },
          { strategy: "truncate", error: "The model could not answer this prompt." },
          { strategy: "contextanvil", delta: "cause." },
          {
            strategy: "contextanvil",
            done: true,
            prompt_tokens: 12,
            cost_usd: 0.0001,
            latency_ms: 900,
          },
        ),
    });
    await open();
    const run = await buildOwn();
    await waitFor(() =>
      expect(api.to("/assemble").at(-1)?.body).toMatchObject({
        custom: { query: "Why?" },
        toggles: { history_summary: false },
      }),
    );
    fireEvent.change(screen.getByLabelText("API key"), { target: { value: " sk-test " } });
    fireEvent.click(run);
    const card = await screen.findByRole("article", { name: "ContextAnvil", hidden: true });
    await waitFor(() => expect(card).toHaveTextContent("Because.12 tokens"));
    expect(screen.getByRole("article", { name: "Cut off", hidden: true })).toHaveTextContent(
      "could not answer",
    );
    expect(screen.getAllByRole("article", { hidden: true })).toHaveLength(2); // all that answered
    const sent = api.to("/answers/live")[0];
    expect(sent?.headers.get("X-User-Api-Key")).toBe("sk-test");
    expect(JSON.stringify(sent?.body)).not.toContain("sk-test");
  });

  it("says when to come back after too many live runs", async () => {
    fakeApi({
      "/answers/live": () =>
        json({ detail: "Too many requests." }, { status: 429, headers: { "Retry-After": "1500" } }),
    });
    await open();
    fireEvent.click(await buildOwn());
    expect(await screen.findByRole("alert", { hidden: true })).toHaveTextContent(
      "try again in 25 minutes",
    );
  });
});
