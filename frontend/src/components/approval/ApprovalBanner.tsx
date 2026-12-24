import { Hourglass } from "lucide-react";

import { Button } from "@/components/ui/button";

interface ApprovalBannerProps {
  onReview: () => void;
}

/** Shown in the chat while the approval dialog is minimized. */
export function ApprovalBanner({ onReview }: ApprovalBannerProps) {
  return (
    <div
      role="status"
      className="mx-auto flex w-full max-w-3xl items-center gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm"
    >
      <Hourglass
        className="size-4 shrink-0 text-amber-600 dark:text-amber-400"
        aria-hidden
      />
      <span className="flex-1 font-medium">Plan waiting for approval</span>
      <Button size="sm" onClick={onReview}>
        Review
      </Button>
    </div>
  );
}
