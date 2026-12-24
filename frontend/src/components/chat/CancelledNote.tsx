import { Ban } from "lucide-react";

/** A turn whose plan the user rejected. */
export function CancelledNote() {
  return (
    <p className="flex items-center gap-2 text-sm text-muted-foreground italic">
      <Ban className="size-3.5" aria-hidden />
      Cancelled by you
    </p>
  );
}
