import { AgentStep } from "@/components/agents/AgentStep";
import type { AgentStepState } from "@/store/runStore";

interface AgentTimelineProps {
  steps: AgentStepState[];
}

export function AgentTimeline({ steps }: AgentTimelineProps) {
  return (
    <section aria-label="Agent activity">
      <ol
        aria-live="polite"
        aria-relevant="additions text"
        className="relative space-y-3"
      >
        {steps.map((step) => (
          <AgentStep key={step.id} step={step} />
        ))}
      </ol>
    </section>
  );
}
