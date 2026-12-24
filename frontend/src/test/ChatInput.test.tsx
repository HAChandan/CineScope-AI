import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ChatInput } from "@/components/chat/ChatInput";

function setup() {
  const onSend = vi.fn();
  render(<ChatInput onSend={onSend} />);
  const input = screen.getByRole("textbox", { name: "Message" });
  const send = screen.getByRole("button", { name: "Send" });
  return { onSend, input, send };
}

describe("ChatInput", () => {
  it("disables Send while the message is empty or blank", () => {
    const { input, send } = setup();
    expect(send).toBeDisabled();
    fireEvent.change(input, { target: { value: "   " } });
    expect(send).toBeDisabled();
    fireEvent.change(input, { target: { value: "Top films?" } });
    expect(send).toBeEnabled();
  });

  it("sends the trimmed message on Enter and clears the input", () => {
    const { onSend, input } = setup();
    fireEvent.change(input, { target: { value: "  Revenue per store?  " } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onSend).toHaveBeenCalledWith("Revenue per store?");
    expect(input).toHaveValue("");
  });

  it("does not send on Shift+Enter", () => {
    const { onSend, input } = setup();
    fireEvent.change(input, { target: { value: "Line one" } });
    fireEvent.keyDown(input, { key: "Enter", shiftKey: true });
    expect(onSend).not.toHaveBeenCalled();
    expect(input).toHaveValue("Line one");
  });

  it("does not send an empty message on Enter", () => {
    const { onSend, input } = setup();
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onSend).not.toHaveBeenCalled();
  });

  it("sends with the Send button", () => {
    const { onSend, input, send } = setup();
    fireEvent.change(input, { target: { value: "How many films?" } });
    fireEvent.click(send);
    expect(onSend).toHaveBeenCalledWith("How many films?");
  });
});
