import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ChatInput, MAX_MESSAGE_CHARS } from "@/components/chat/ChatInput";
import { FollowUpChips } from "@/components/chat/FollowUpChips";
import { LiveTurn } from "@/components/chat/LiveTurn";
import { UserMessage } from "@/components/chat/UserMessage";
import { TooltipProvider } from "@/components/ui/tooltip";
import { CHAT_INPUT_ID, focusChatInput } from "@/lib/shortcuts";
import { initialRunData } from "@/store/runReducer";

describe("UserMessage", () => {
  it("asks the same question again and offers copy", () => {
    const onAskAgain = vi.fn();
    render(
      <TooltipProvider>
        <UserMessage text="How many films?" onAskAgain={onAskAgain} />
      </TooltipProvider>,
    );
    expect(
      screen.getByRole("button", { name: "Copy question" }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
    expect(onAskAgain).toHaveBeenCalledWith("How many films?");
  });

  it('disables "Ask again" while a run is going', () => {
    render(
      <TooltipProvider>
        <UserMessage text="Q" onAskAgain={vi.fn()} disabled />
      </TooltipProvider>,
    );
    expect(screen.getByRole("button", { name: "Ask again" })).toBeDisabled();
  });
});

describe("FollowUpChips", () => {
  it("sends the chip text as the next question", () => {
    const onAsk = vi.fn();
    render(<FollowUpChips onAsk={onAsk} />);
    expect(screen.getAllByRole("button")).toHaveLength(3);
    fireEvent.click(screen.getByRole("button", { name: "Show monthly trend" }));
    expect(onAsk).toHaveBeenCalledWith("Show monthly trend");
  });
});

describe("ChatInput limit and focus", () => {
  it("caps the message at the backend limit and shows a counter near it", () => {
    render(<ChatInput onSend={vi.fn()} />);
    const input = screen.getByRole("textbox", { name: "Message" });
    expect(input).toHaveAttribute("maxLength", String(MAX_MESSAGE_CHARS));
    expect(screen.queryByText(/\/ 2000/)).not.toBeInTheDocument();
    fireEvent.change(input, { target: { value: "x".repeat(1600) } });
    expect(screen.getByText("1600 / 2000")).toBeInTheDocument();
  });

  it("focusChatInput focuses the input, but not a disabled one", () => {
    const { rerender } = render(<ChatInput onSend={vi.fn()} />);
    expect(focusChatInput()).toBe(true);
    expect(document.activeElement?.id).toBe(CHAT_INPUT_ID);
    rerender(<ChatInput onSend={vi.fn()} disabled />);
    expect(focusChatInput()).toBe(false);
  });
});

describe("LiveTurn retry", () => {
  const failed = {
    ...initialRunData,
    threadId: "t",
    question: "Q?",
    status: "error" as const,
    error: "Boom",
  };

  it("resends the question from the error banner", () => {
    const onRetry = vi.fn();
    render(<LiveTurn run={failed} onRetry={onRetry} />);
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledWith("Q?");
  });

  it("hides Retry when asking is not possible", () => {
    render(<LiveTurn run={failed} />);
    expect(
      screen.queryByRole("button", { name: "Retry" }),
    ).not.toBeInTheDocument();
  });
});
