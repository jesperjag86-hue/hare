import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ApiOptions } from "./api";
import { RunPage } from "./components/RunPage";
import { RunsPage } from "./components/RunsPage";
import { setEditorName } from "./editor";
import { pageFor } from "./routes";
import type { Run } from "./runs";
import { jsonResponse, MAIL, questionResponse, REPLY } from "./test-helpers";

const ID = "hare-20261209-aaaa";
const INFO = { app: "HARE", horizon_url: "http://localhost:3000" };
const SUMMARY = "Mette Larsen: covered (§4.2 Water damage). Draft reply ready to check and send.";

function run(overrides: Partial<Run> = {}): Run {
  return {
    id: ID,
    task_short_id: "by6f",
    title: "Am I covered? Water damage",
    file_name: "question_mette.txt",
    status: "READY",
    status_label: "Ready to send",
    source: { mail_id: "m7", from: "Mette Larsen <mette.larsen@kunde.test>", subject: "Am I covered? Water damage" },
    answer: questionResponse(),
    result: { summary: SUMMARY, values: questionResponse().question.values },
    error: null,
    reads: 1,
    history: [
      { number: 1, started_at: "2026-12-09T09:00:02+00:00", finished_at: "2026-12-09T09:00:20+00:00", outcome: "ok",
        settings_hash: "1a2b3c4d5e6f7a8b", result: { summary: SUMMARY }, error: null },
    ],
    settings_hash: "1a2b3c4d5e6f7a8b",
    mail_sha256: "ab".repeat(32),
    mail_url: `/api/runs/${ID}/mail`,
    created_at: "2026-12-09T09:00:00+00:00",
    started_at: "2026-12-09T09:00:02+00:00",
    ready_at: "2026-12-09T09:00:20+00:00",
    stored_at: null,
    ...overrides,
  };
}

/** A fake run service: `routes` maps "METHOD path" to a response body (or a function returning a Response). */
function fakeService(routes: Record<string, unknown | ((init?: RequestInit) => Response)>) {
  const fetchFn = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const answer = routes[`${init?.method ?? "GET"} ${String(url)}`];
    if (answer === undefined) return jsonResponse({ detail: "HARE has no run with this id" }, 404);
    return typeof answer === "function" ? (answer as (init?: RequestInit) => Response)(init) : jsonResponse(answer);
  });
  const api: ApiOptions = { base: "/api", fetchFn: fetchFn as unknown as typeof fetch };
  return { api, fetchFn };
}

const BASE = {
  "GET /api/info": INFO,
  [`GET /api/runs/${ID}/mail`]: () => new Response(MAIL, { headers: { "Content-Type": "text/plain" } }),
  [`GET /api/runs?sha=${"ab".repeat(32)}`]: { runs: [] },
};

beforeEach(() => setEditorName(""));

describe("RunPage", () => {
  it("shows the question a Horizon card links to: the mail, the verdict and the reply to edit", async () => {
    const { api } = fakeService({ ...BASE, [`GET /api/runs/${ID}`]: run() });
    render(<RunPage id={ID} api={api} />);
    const card = await screen.findByRole("article", { name: "Run Am I covered? Water damage" });
    expect(within(card).getByText("Ready to send")).toHaveClass("badge-run-ready");
    expect(within(card).getByText(SUMMARY)).toBeInTheDocument();
    expect(await within(card).findByText(/My washing machine leaked/)).toBeInTheDocument();
    expect(within(card).getByLabelText("Reply to the customer")).toHaveValue(REPLY);
    expect(within(card).getByRole("link", { name: "Card #by6f ↗" })).toHaveAttribute("href", "http://localhost:3000/t/by6f");
    expect(await screen.findByRole("link", { name: "← Horizon" })).toHaveAttribute("href", "http://localhost:3000");
  });

  it("saves an edited reply with the employee's name, then sends it", async () => {
    const edited = "Dear Mette,\n\nYes, covered.\n\nAnna";
    const corrected = run({ corrected: { values: { ...run().result!.values!, reply: edited }, read_values: { reply: REPLY }, problems: [], summary: SUMMARY } });
    const sent = run({ status: "STORED", status_label: "Sent", stored_at: "2026-12-09T09:05:00+00:00", stored_by: "Anna" });
    const { api, fetchFn } = fakeService({
      ...BASE,
      [`GET /api/runs/${ID}`]: run(),
      [`POST /api/runs/${ID}/corrections`]: corrected,
      [`POST /api/runs/${ID}/store`]: sent,
    });
    setEditorName("Anna");
    render(<RunPage id={ID} api={api} />);
    const box = await screen.findByLabelText("Reply to the customer");
    const user = userEvent.setup();
    await user.clear(box);
    await user.type(box, edited);
    await user.click(screen.getByRole("button", { name: "Send the reply" }));
    expect(await screen.findByText(/The reply is sent to the customer by Anna/)).toBeInTheDocument();
    const posts = fetchFn.mock.calls.filter(([, init]) => init?.method === "POST");
    expect(posts.map(([url]) => String(url))).toEqual([`/api/runs/${ID}/corrections`, `/api/runs/${ID}/store`]);
    expect(JSON.parse(String(posts[0][1]?.body))).toEqual({ by: "Anna", changes: [{ field: "reply", value: edited }] });
    expect(JSON.parse(String(posts[1][1]?.body))).toEqual({ by: "Anna" });
  });

  it("asks for a name before saving an edit", async () => {
    const { api, fetchFn } = fakeService({ ...BASE, [`GET /api/runs/${ID}`]: run() });
    render(<RunPage id={ID} api={api} />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Reply to the customer"), " PS");
    await user.click(screen.getByRole("button", { name: "Save the draft" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Type your name at the top of the page first.");
    expect(fetchFn.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(0);
  });

  it("shows a question still being answered", async () => {
    const { api } = fakeService({ ...BASE, [`GET /api/runs/${ID}`]: run({ status: "RUNNING", status_label: "Answering", answer: null }) });
    render(<RunPage id={ID} api={api} pollMs={60000} />);
    expect(await screen.findByText(/Answering from the customer's policy/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Reply to the customer")).toBeNull();
  });
});

describe("RunsPage", () => {
  it("lists the questions with their verdict, each linking to its run", async () => {
    const { api } = fakeService({ "GET /api/info": INFO, "GET /api/runs": { runs: [run()] },
      "GET /api/accuracy": { stored_runs: 0, corrected_runs: 0, fields: [] } });
    render(<RunsPage api={api} />);
    const table = await screen.findByRole("table", { name: "Runs" });
    expect(within(table).getByRole("link", { name: "Am I covered? Water damage" })).toHaveAttribute("href", `/runs/${ID}`);
    expect(within(table).getByText("Covered", { selector: "span" })).toHaveClass("covered-yes");
    expect(within(table).getByText("Mette Larsen")).toBeInTheDocument();
  });
});

describe("routes", () => {
  it("maps paths to pages", () => {
    expect(pageFor(`/runs/${ID}`).type).toBe(RunPage);
    expect(pageFor("/runs").type).toBe(RunsPage);
  });
});
