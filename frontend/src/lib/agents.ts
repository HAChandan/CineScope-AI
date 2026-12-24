import {
  BarChart3,
  Brain,
  Database,
  Globe,
  PenLine,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";

import type { AgentKey } from "@/types/api";

/** How an agent looks everywhere in the UI (docs/FRONTEND_PLAN.md Section 3). */
export interface AgentIdentity {
  key: AgentKey;
  label: string;
  icon: LucideIcon;
  /** Tailwind classes for the agent's accent color, light and dark. */
  accent: {
    text: string;
    bg: string;
    border: string;
    dot: string;
  };
}

export const AGENTS: Record<AgentKey, AgentIdentity> = {
  supervisor: {
    key: "supervisor",
    label: "Supervisor",
    icon: Brain,
    accent: {
      text: "text-violet-700 dark:text-violet-300",
      bg: "bg-violet-50 dark:bg-violet-950/40",
      border: "border-violet-200 dark:border-violet-900",
      dot: "bg-violet-500",
    },
  },
  sql_agent: {
    key: "sql_agent",
    label: "SQL Agent",
    icon: Database,
    accent: {
      text: "text-blue-700 dark:text-blue-300",
      bg: "bg-blue-50 dark:bg-blue-950/40",
      border: "border-blue-200 dark:border-blue-900",
      dot: "bg-blue-500",
    },
  },
  research_agent: {
    key: "research_agent",
    label: "Research Agent",
    icon: Globe,
    accent: {
      text: "text-emerald-700 dark:text-emerald-300",
      bg: "bg-emerald-50 dark:bg-emerald-950/40",
      border: "border-emerald-200 dark:border-emerald-900",
      dot: "bg-emerald-500",
    },
  },
  analyst: {
    key: "analyst",
    label: "Data Analyst",
    icon: BarChart3,
    accent: {
      text: "text-amber-700 dark:text-amber-300",
      bg: "bg-amber-50 dark:bg-amber-950/40",
      border: "border-amber-200 dark:border-amber-900",
      dot: "bg-amber-500",
    },
  },
  writer: {
    key: "writer",
    label: "Writer",
    icon: PenLine,
    accent: {
      text: "text-pink-700 dark:text-pink-300",
      bg: "bg-pink-50 dark:bg-pink-950/40",
      border: "border-pink-200 dark:border-pink-900",
      dot: "bg-pink-500",
    },
  },
  critic: {
    key: "critic",
    label: "Critic",
    icon: ShieldCheck,
    accent: {
      text: "text-slate-700 dark:text-slate-300",
      bg: "bg-slate-50 dark:bg-slate-900/40",
      border: "border-slate-200 dark:border-slate-800",
      dot: "bg-slate-500",
    },
  },
};

/** Display order (the usual order agents run in). */
export const AGENT_ORDER: AgentKey[] = [
  "supervisor",
  "sql_agent",
  "research_agent",
  "analyst",
  "writer",
  "critic",
];

export function getAgent(key: AgentKey): AgentIdentity {
  return AGENTS[key];
}
