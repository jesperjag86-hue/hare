// The only place that knows the pipeline API. Types mirror `QuestionResponse` in
// pipeline/server.py (documented at /api/openapi.json).

export type Status = "ok" | "partial" | "failed";

// A value the pipeline wrote: mostly text and numbers; clauses and issues are lists of
// text, complete is true/false.
export type Value = string | number | boolean | null | Value[] | { [key: string]: Value };

export interface StepReport {
  status: string;
  cache?: string | null;
  key?: string | null;
  seconds?: number | null;
  input_tokens?: number | null;
  output_tokens?: number | null;
  used_params?: string[] | null;
  error?: string | null;
}

export interface QuestionPayload {
  customer: string;
  mail_path: string;
  status: Status;
  values: Record<string, Value>;
  warnings: string[];
  nodes: Record<string, { status: string; key: string | null; cache: string | null; error?: string | null }>;
}

export interface QuestionResponse {
  status: Status;
  question: QuestionPayload;
  steps: Record<string, StepReport>;
  problems: string[];
}

export class ApiError extends Error {
  readonly httpStatus?: number;

  constructor(message: string, httpStatus?: number) {
    super(message);
    this.name = "ApiError";
    this.httpStatus = httpStatus;
  }
}

export interface ApiOptions {
  base: string; // e.g. "/api"
  fetchFn: typeof fetch;
}

export function defaultApiOptions(): ApiOptions {
  return { base: import.meta.env.VITE_API_BASE ?? "/api", fetchFn: (...args) => fetch(...args) };
}

export async function errorDetail(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") return body.detail;
  } catch {
    // not JSON: fall through
  }
  return `The server answered with HTTP ${response.status}`;
}

/** Send one question mail (plain text) to the pipeline and return its answer. */
export async function answerQuestion(file: File, options: ApiOptions = defaultApiOptions()): Promise<QuestionResponse> {
  let response: Response;
  try {
    response = await options.fetchFn(`${options.base}/questions`, {
      method: "POST",
      headers: { "Content-Type": "text/plain; charset=utf-8", "X-Filename": encodeURIComponent(file.name) },
      body: file,
    });
  } catch {
    throw new ApiError("Could not reach the server. Check your connection and try again.");
  }
  if (!response.ok) throw new ApiError(await errorDetail(response), response.status);
  return (await response.json()) as QuestionResponse;
}

/** True when the API answers its health check. */
export async function isHealthy(options: ApiOptions = defaultApiOptions()): Promise<boolean> {
  try {
    const response = await options.fetchFn(`${options.base}/health`);
    return response.ok && (await response.json())?.status === "ok";
  } catch {
    return false;
  }
}
