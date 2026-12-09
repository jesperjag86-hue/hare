import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App, questionMail } from "./App";
import { jsonResponse, mailFile, mockApi, questionResponse } from "./test-helpers";

async function upload(files: File[]) {
  const user = userEvent.setup({ applyAccept: false });
  await user.upload(screen.getByTestId("file-input"), files);
}

describe("App", () => {
  it("shows the Howden name and the app in the header", async () => {
    render(<App api={mockApi(() => jsonResponse(questionResponse())).api} />);
    expect(screen.getByRole("banner")).toHaveTextContent("Howden");
    expect(screen.getByRole("heading", { name: "Coverage questions" })).toBeInTheDocument();
    expect(await screen.findByText("Server ready")).toBeInTheDocument();
  });

  it("shows the verdict, the clauses and the draft reply", async () => {
    render(<App api={mockApi(() => jsonResponse(questionResponse())).api} />);
    await upload([mailFile("q.txt")]);
    const card = await screen.findByRole("article", { name: "Result for q.txt" });
    expect(await within(card).findByText("H-204518")).toBeInTheDocument();
    expect(within(card).getAllByText("Covered")[0]).toHaveClass("covered-yes");
    expect(within(card).getByRole("row", { name: /^Clauses/ })).toHaveTextContent("§4.2 Water damage");
    expect(within(card).getByRole("region", { name: "Draft reply" })).toHaveTextContent("Yes, this is covered (§4.2)");
    expect(within(card).getByRole("status", { name: "The answer rests on the customer's own policy" })).toBeInTheDocument();
  });

  it("shows what to check when the answer is unclear", async () => {
    const base = questionResponse();
    const unclear = questionResponse({
      status: "ok",
      question: { ...base.question, values: { ...base.question.values, covered: "unclear", clauses: [],
        issues: ["No policy found for the sender: find the customer by hand"], complete: false } },
    });
    render(<App api={mockApi(() => jsonResponse(unclear)).api} />);
    await upload([mailFile()]);
    expect(await screen.findByRole("list", { name: "Issues" })).toHaveTextContent("No policy found for the sender");
    expect(screen.getAllByText("Unclear")[0]).toHaveClass("covered-unclear");
  });

  it("sends a written question as a mail", async () => {
    const { api, fetchFn } = mockApi(() => jsonResponse(questionResponse()));
    render(<App api={api} />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Subject"), "Water damage");
    await user.type(screen.getByLabelText("The customer's question"), "My washing machine leaked.");
    await user.click(screen.getByRole("button", { name: "Answer" }));
    await screen.findByRole("article", { name: "Result for Water damage.txt" });
    const sent = fetchFn.mock.calls.find(([url]) => String(url).endsWith("/questions"))![1].body as File;
    expect(await sent.text()).toBe(questionMail("Mette Larsen <mette.larsen@kunde.test>", "Water damage", "My washing machine leaked."));
  });

  it("rejects files that are not text mails before sending", async () => {
    const { api, fetchFn } = mockApi(() => jsonResponse(questionResponse()));
    render(<App api={api} />);
    await upload([new File(["%PDF"], "policy.pdf", { type: "application/pdf" })]);
    expect(await screen.findByRole("alert", { name: "Rejected files" })).toHaveTextContent("policy.pdf: not a text mail");
    expect(fetchFn.mock.calls.filter(([url]) => String(url).endsWith("/questions"))).toHaveLength(0);
  });
});
