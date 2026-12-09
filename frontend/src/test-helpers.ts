import { vi } from "vitest";
import type { ApiOptions, QuestionResponse } from "./api";

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

export const MAIL = "From: Mette Larsen <mette.larsen@kunde.test>\nSubject: Am I covered?\n\nMy washing machine leaked.\n";
export const REPLY = "Dear Mette Larsen,\n\nYes, this is covered (§4.2).\n\nKind regards, Customer Service";

export function mailFile(name = "question.txt", text = MAIL): File {
  return new File([text], name, { type: "text/plain" });
}

export function questionResponse(overrides: Partial<QuestionResponse> = {}): QuestionResponse {
  return {
    status: "ok",
    question: {
      customer: "",
      mail_path: "question.txt",
      status: "ok",
      values: {
        sender: "Mette Larsen",
        email: "mette.larsen@kunde.test",
        customer: "Mette Larsen",
        policy_number: "H-204518",
        product: "Home contents insurance",
        currency: "DKK",
        policy_clauses: ["§4.2 Water damage", "§4.5 Groundwater and rising damp"],
        question: "Am I covered?",
        covered: "yes",
        clauses: ["§4.2 Water damage"],
        deductible: 2500,
        reply: REPLY,
        issues: [],
        complete: true,
      },
      warnings: [],
      nodes: {},
    },
    steps: {
      parse: { status: "ok", cache: "miss", seconds: 0.01, input_tokens: 0, output_tokens: 0 },
      answer: { status: "ok", cache: "miss", seconds: 0.8, input_tokens: 100, output_tokens: 20 },
    },
    problems: [],
    ...overrides,
  };
}

/** API options whose fetch is a mock: /health answers ok, /questions answers with `questions`. */
export function mockApi(questions: (request: RequestInit | undefined) => Response | Promise<Response>): {
  api: ApiOptions;
  fetchFn: ReturnType<typeof vi.fn>;
} {
  const fetchFn = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    if (String(url).endsWith("/health")) return jsonResponse({ status: "ok" });
    return questions(init);
  });
  return { api: { base: "/api", fetchFn: fetchFn as unknown as typeof fetch }, fetchFn };
}
