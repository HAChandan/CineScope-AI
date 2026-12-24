import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SuggestedQuestions } from "@/components/chat/SuggestedQuestions";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("SuggestedQuestions", () => {
  it("shows labelled cards from the API and sends the clicked question", async () => {
    const questions = [
      "Which 5 countries have the most customers?",
      "What are the current trends in the movie streaming industry?",
    ];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () => new Response(JSON.stringify(questions), { status: 200 }),
      ),
    );
    const onAsk = vi.fn();
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={client}>
        <SuggestedQuestions onAsk={onAsk} />
      </QueryClientProvider>,
    );

    const card = await screen.findByRole("button", {
      name: /Which 5 countries/,
    });
    expect(card).toHaveTextContent("Database");
    expect(
      screen.getByRole("button", { name: /streaming industry/ }),
    ).toHaveTextContent("Web research");

    fireEvent.click(card);
    expect(onAsk).toHaveBeenCalledWith(
      "Which 5 countries have the most customers?",
    );
  });
});
