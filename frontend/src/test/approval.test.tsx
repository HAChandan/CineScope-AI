import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PlanApprovalDialog } from "@/components/approval/PlanApprovalDialog";
import { restorePendingApproval } from "@/hooks/useChatStream";
import { cleanSteps, isCancelledReport, planChanged } from "@/lib/plan";
import { useRunStore } from "@/store/runStore";

const PLAN = [
  "Query revenue by category",
  "Research streaming trends",
  "Write the report",
];

function setup() {
  const onDecide = vi.fn();
  const onMinimize = vi.fn();
  render(
    <PlanApprovalDialog
      open
      onMinimize={onMinimize}
      question="Top categories and trends?"
      plan={PLAN}
      onDecide={onDecide}
    />,
  );
  const button = (name: string) => screen.getByRole("button", { name });
  const step = (n: number) =>
    screen.getByRole("textbox", { name: `Step ${n}` });
  return { onDecide, onMinimize, button, step };
}

describe("plan helpers", () => {
  it("cleans steps and detects real changes only", () => {
    expect(cleanSteps([" a ", "", "  ", "b"])).toEqual(["a", "b"]);
    expect(planChanged(["a", "b"], ["a ", "b", ""])).toBe(false);
    expect(planChanged(["a", "b"], ["b", "a"])).toBe(true);
    expect(isCancelledReport(" Request cancelled by user. ")).toBe(true);
  });
});

describe("PlanApprovalDialog", () => {
  it("shows the question and the steps; Approve sends no plan", () => {
    const { onDecide, button, step } = setup();
    expect(screen.getByText("Review the plan")).toBeInTheDocument();
    expect(screen.getByText(/Top categories and trends\?/)).toBeInTheDocument();
    expect(step(2)).toHaveValue("Research streaming trends");
    expect(button("Approve with edits")).toBeDisabled();
    fireEvent.click(button("Approve"));
    expect(onDecide).toHaveBeenCalledWith("approve");
  });

  it('removing a step enables "Approve with edits" and sends the edited plan', () => {
    const { onDecide, button } = setup();
    fireEvent.click(button("Delete step 2"));
    expect(button("Approve")).toBeDisabled();
    fireEvent.click(button("Approve with edits"));
    expect(onDecide).toHaveBeenCalledWith("edit", [
      "Query revenue by category",
      "Write the report",
    ]);
  });

  it("edits text inline, reorders, adds a step and drops blank ones", () => {
    const { onDecide, button, step } = setup();
    fireEvent.change(step(1), { target: { value: "Query revenue per store" } });
    fireEvent.click(button("Move step 3 up"));
    fireEvent.click(button("Add step"));
    expect(step(4)).toHaveValue("");
    fireEvent.click(button("Approve with edits"));
    expect(onDecide).toHaveBeenCalledWith("edit", [
      "Query revenue per store",
      "Write the report",
      "Research streaming trends",
    ]);
  });

  it("cannot approve an emptied plan with edits", () => {
    const { button } = setup();
    for (let i = 0; i < PLAN.length; i++)
      fireEvent.click(button("Delete step 1"));
    expect(button("Approve with edits")).toBeDisabled();
  });

  it("Reject sends reject; Esc only minimizes", () => {
    const { onDecide, onMinimize, button } = setup();
    fireEvent.keyDown(document.activeElement ?? document.body, {
      key: "Escape",
    });
    expect(onMinimize).toHaveBeenCalled();
    expect(onDecide).not.toHaveBeenCalled();
    fireEvent.click(button("Reject"));
    expect(onDecide).toHaveBeenCalledWith("reject");
  });
});

describe("restorePendingApproval / continueRun", () => {
  beforeEach(() => useRunStore.getState().reset());

  it("turns a saved pending plan into a live turn waiting for approval", () => {
    const restored = restorePendingApproval({
      thread_id: "t1",
      title: "T",
      turns: [
        {
          question: "Old",
          plan: [],
          sql_results: [],
          research_findings: [],
          charts: [],
          insights: [],
          final_report: "R",
          sources: [],
        },
        {
          question: "New?",
          plan: PLAN,
          sql_results: [],
          research_findings: [],
          charts: [],
          insights: [],
          final_report: "",
          sources: [],
        },
      ],
      pending_interrupt: { type: "plan_approval", plan: PLAN },
    });
    expect(restored).toBe(true);
    expect(useRunStore.getState()).toMatchObject({
      threadId: "t1",
      question: "New?",
      baseTurnCount: 1,
      status: "awaiting_approval",
      pendingApproval: { plan: PLAN },
    });
  });

  it("does nothing when no plan is pending", () => {
    expect(
      restorePendingApproval({
        thread_id: "t1",
        title: "T",
        turns: [],
        pending_interrupt: null,
      }),
    ).toBe(false);
    expect(useRunStore.getState().status).toBe("idle");
  });

  it("continueRun keeps the edited plan and starts streaming", () => {
    const store = useRunStore.getState();
    store.startRun("t1", "Q");
    store.applyEvent({
      event: "interrupt",
      data: { type: "plan_approval", plan: PLAN },
    });
    store.continueRun(["Only this"]);
    expect(useRunStore.getState()).toMatchObject({
      status: "streaming",
      plan: ["Only this"],
      pendingApproval: null,
    });
  });
});
