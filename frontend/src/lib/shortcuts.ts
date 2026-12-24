/** The chat input's element id, so a shortcut can focus it from anywhere. */
export const CHAT_INPUT_ID = "chat-input";

const isMac =
  typeof navigator !== "undefined" &&
  /Mac|iPhone|iPad/.test(navigator.platform);
export const MOD_KEY = isMac ? "⌘" : "Ctrl";

export const SHORTCUTS = {
  focusInput: `${MOD_KEY}+K`,
  newChat: `${MOD_KEY}+Shift+O`,
} as const;

export function focusChatInput(): boolean {
  const input = document.getElementById(CHAT_INPUT_ID);
  if (!(input instanceof HTMLTextAreaElement) || input.disabled) return false;
  input.focus();
  return true;
}
