import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createElement } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { answers, assembled, fakeApi, json, scenario, summary, swept } from "./helpers";

const FOLDER = "/data/examples/support-bot";
const DEFAULT = `${FOLDER}/tool_retrieval-compression-cache_friendly.json`;
const files = {
  "/data/examples/scenarios.json": () => json([summary]),
  [`${FOLDER}/scenario.json`]: () => json(scenario),
  [`${FOLDER}/answers.json`]: () => json(answers),
  [`${FOLDER}/texts.json`]: () =>
    json({ "docs/refunds/7": "Refunds take\n[...]\nyour card.", "docs/refunds/9": "Wrong size" }),
  [DEFAULT]: () => json(swept()),
};

// What visitors get by default: no address of a server, so nothing but files.
beforeEach(() => {
  vi.resetModules();
  vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "");
});

async function open() {
  const { Playground } = await import("@/components/playground/playground");
  const { Providers } = await import("@/components/playground/providers");
  const { render } = await import("@testing-library/react");
  return render(createElement(Providers, null, createElement(Playground)));
}

describe("the playground without a server", () => {
  it("shows an example from files alone, and offers nothing that needs a server", async () => {
    const api = fakeApi(files);
    await open();
    expect(await screen.findByTestId("totals")).toHaveTextContent("90 to 60");
    expect(await screen.findByText("contextanvil at 2000")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Paste your own", hidden: true })).toBeNull();
    expect(screen.queryByRole("button", { name: "Run live", hidden: true })).toBeNull();
    expect(api.calls.every((c) => c.path.startsWith("/data/examples/"))).toBe(true);
  });

  it("moves a typed budget to the nearest position of the slider", async () => {
    fakeApi(files);
    await open();
    await screen.findByTestId("totals");
    const field = screen.getByRole("spinbutton", { name: "Token budget" });
    await userEvent.clear(field);
    await userEvent.type(field, "2130{Enter}");
    expect(field).toHaveValue("2,100");
    expect(screen.getByRole("img", { name: "60 of 2,100 tokens are used" })).toBeVisible();
    // One position, not 50 tokens: 2,150 would jump back, and the key would seem broken.
    await userEvent.type(field, "{ArrowUp}");
    expect(field).toHaveValue("2,200");
    await userEvent.type(field, "{ArrowDown}");
    expect(field).toHaveValue("2,100");
  });

  it("shows what was cut from a document, in the version of this prompt", async () => {
    fakeApi(files);
    await open();
    await userEvent.click(await screen.findByRole("button", { name: /refunds/ }));
    const sheet = await screen.findByRole("dialog", { name: "refunds" });
    await waitFor(() =>
      expect(sheet.querySelector("del")).toHaveTextContent("five days and go back"),
    );
    expect(within(sheet).queryByText(/Wrong size/)).toBeNull();
  });

  it("loads the file for other options, and says so if that fails", async () => {
    let broken = true;
    const path = `${FOLDER}/tool_retrieval-cache_friendly.json`;
    const api = fakeApi({
      ...files,
      [path]: () => (broken ? new Response("", { status: 404 }) : json(swept(() => full))),
    });
    const full = assembled("full").report;
    await open();
    await screen.findByTestId("totals");
    fireEvent.click(screen.getByRole("switch", { name: "Shorten items", hidden: true }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("This example could not be loaded (error 404).");
    broken = false;
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    expect(api.to(path)).toHaveLength(2);
    const kept = screen.getByRole("region", { name: "Kept" });
    expect(within(kept).getByText("hours")).toBeInTheDocument();
  });
});
