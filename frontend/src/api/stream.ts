import {
  EventStreamContentType,
  fetchEventSource,
} from "@microsoft/fetch-event-source";

import { ApiError, NETWORK_ERROR_MESSAGE } from "@/api/client";
import { apiBaseUrl } from "@/lib/env";
import type { ApprovalDecision, StreamEvent } from "@/types/api";

export interface ChatBody {
  thread_id: string;
  message: string;
  require_approval?: boolean;
}

export interface ResumeBody {
  thread_id: string;
  decision: ApprovalDecision;
  plan?: string[];
}

type EventName = StreamEvent["event"];

const EVENT_NAMES: ReadonlySet<string> = new Set<EventName>([
  "run_start",
  "plan",
  "interrupt",
  "agent_start",
  "agent_end",
  "sql",
  "research",
  "chart",
  "insights",
  "token",
  "review",
  "final",
  "error",
  "done",
]);

/** Turns one SSE message into a StreamEvent, or null for pings and unknown events. */
export function parseStreamMessage(
  event: string,
  data: string,
): StreamEvent | null {
  if (!EVENT_NAMES.has(event)) {
    if (event && import.meta.env.DEV)
      console.warn(`Ignoring unknown stream event "${event}"`);
    return null;
  }
  return { event, data: data ? JSON.parse(data) : {} } as StreamEvent;
}

async function errorFromResponse(response: Response): Promise<ApiError> {
  let message = `Request failed (${response.status})`;
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") message = body.detail;
    else if (Array.isArray(body.detail)) {
      message =
        body.detail
          .map((d: { msg?: string }) => d.msg)
          .filter(Boolean)
          .join("; ") || message;
    }
  } catch {
    // Not JSON: keep the generic message.
  }
  return new ApiError(response.status, message);
}

/**
 * POSTs `body` to `path` and calls `onEvent` for every event until the stream ends.
 * Resolves when the stream closes or `signal` aborts; rejects with ApiError on HTTP or
 * network errors. It never reconnects on its own.
 */
async function openStream(
  path: string,
  body: object,
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  try {
    await fetchEventSource(`${apiBaseUrl}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: EventStreamContentType,
      },
      body: JSON.stringify(body),
      signal,
      openWhenHidden: true,
      async onopen(response) {
        if (!response.ok) throw await errorFromResponse(response);
        const type = response.headers.get("content-type") ?? "";
        if (!type.startsWith(EventStreamContentType)) {
          throw new ApiError(
            response.status,
            "The server did not return an event stream.",
          );
        }
      },
      onmessage(message) {
        const event = parseStreamMessage(message.event, message.data);
        if (event) onEvent(event);
      },
      onerror(error) {
        throw error; // stop the library's automatic retry
      },
    });
  } catch (error) {
    if (signal.aborted || error instanceof ApiError) throw error;
    throw new ApiError(0, NETWORK_ERROR_MESSAGE);
  }
}

export function startChatStream(
  body: ChatBody,
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  return openStream("/chat", body, onEvent, signal);
}

export function resumeChatStream(
  body: ResumeBody,
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  return openStream("/chat/resume", body, onEvent, signal);
}
