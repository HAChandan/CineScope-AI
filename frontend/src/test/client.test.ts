import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  apiFetch,
  NETWORK_ERROR_MESSAGE,
  shouldRetry,
} from "@/api/client";

function mockFetch(impl: () => Promise<Response>) {
  vi.stubGlobal("fetch", vi.fn(impl));
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("apiFetch", () => {
  it("returns parsed JSON and calls the /api base URL", async () => {
    mockFetch(
      async () =>
        new Response(JSON.stringify([{ thread_id: "a" }]), { status: 200 }),
    );
    await expect(apiFetch("/threads")).resolves.toEqual([{ thread_id: "a" }]);
    expect(vi.mocked(fetch).mock.calls[0][0]).toBe(
      "http://localhost:8000/api/threads",
    );
  });

  it("sends JSON with a Content-Type header", async () => {
    mockFetch(async () => new Response("{}", { status: 201 }));
    await apiFetch("/threads", { method: "POST", body: "{}" });
    const init = vi.mocked(fetch).mock.calls[0][1] as RequestInit;
    expect(new Headers(init.headers).get("Content-Type")).toBe(
      "application/json",
    );
  });

  it("throws ApiError with the FastAPI detail on errors", async () => {
    mockFetch(
      async () =>
        new Response(JSON.stringify({ detail: "Thread not found" }), {
          status: 404,
        }),
    );
    await expect(apiFetch("/threads/x")).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      message: "Thread not found",
    });
  });

  it("joins validation error messages", async () => {
    const detail = [{ msg: "field required" }, { msg: "too long" }];
    mockFetch(
      async () => new Response(JSON.stringify({ detail }), { status: 422 }),
    );
    await expect(apiFetch("/chat")).rejects.toMatchObject({
      message: "field required; too long",
    });
  });

  it("turns a network failure into a friendly status-0 ApiError", async () => {
    mockFetch(async () => {
      throw new TypeError("Failed to fetch");
    });
    const error = await apiFetch("/health").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).isNetworkError).toBe(true);
    expect((error as ApiError).message).toBe(NETWORK_ERROR_MESSAGE);
  });
});

describe("shouldRetry", () => {
  it("never retries 4xx and retries other failures once", () => {
    expect(shouldRetry(0, new ApiError(404, "x"))).toBe(false);
    expect(shouldRetry(0, new ApiError(0, "x"))).toBe(true);
    expect(shouldRetry(1, new ApiError(500, "x"))).toBe(false);
  });
});
