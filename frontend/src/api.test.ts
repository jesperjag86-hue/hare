import { describe, expect, it, vi } from "vitest";
import { answerQuestion, ApiError, isHealthy } from "./api";
import { jsonResponse, mailFile, mockApi, questionResponse } from "./test-helpers";

describe("answerQuestion", () => {
  it("posts the mail as plain text with its name", async () => {
    const { api, fetchFn } = mockApi(() => jsonResponse(questionResponse()));
    const file = mailFile("spørgsmål.txt");
    const result = await answerQuestion(file, api);
    expect(result.question.values.covered).toBe("yes");
    const [url, init] = fetchFn.mock.calls[0];
    expect(url).toBe("/api/questions");
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({ "Content-Type": "text/plain; charset=utf-8", "X-Filename": encodeURIComponent("spørgsmål.txt") });
    expect(init.body).toBe(file);
  });

  it("shows the API's message", async () => {
    const { api } = mockApi(() => jsonResponse({ detail: "The mail is empty" }, 400));
    await expect(answerQuestion(mailFile(), api)).rejects.toEqual(new ApiError("The mail is empty", 400));
  });

  it("reports an unreachable server", async () => {
    const fetchFn = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(answerQuestion(mailFile(), { base: "/api", fetchFn })).rejects.toThrow("Could not reach the server");
  });
});

describe("isHealthy", () => {
  it("is true only for status ok", async () => {
    expect(await isHealthy(mockApi(() => jsonResponse({})).api)).toBe(true);
    const down = vi.fn().mockRejectedValue(new TypeError("down"));
    expect(await isHealthy({ base: "/api", fetchFn: down })).toBe(false);
  });
});
