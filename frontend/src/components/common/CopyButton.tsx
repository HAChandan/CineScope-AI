import { useEffect, useState } from "react";
import { Check, Copy } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";

interface CopyButtonProps {
  text: string;
  /** Accessible name and visible label (when `showLabel`). */
  label?: string;
  showLabel?: boolean;
  className?: string;
}

export function CopyButton({
  text,
  label = "Copy",
  showLabel = false,
  className,
}: CopyButtonProps) {
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 1500);
    return () => clearTimeout(timer);
  }, [copied]);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      toast.error("Couldn't copy to the clipboard");
    }
  };

  const Icon = copied ? Check : Copy;
  return (
    <Button
      variant="ghost"
      size={showLabel ? "xs" : "icon-xs"}
      onClick={() => void copy()}
      aria-label={copied ? "Copied" : label}
      className={className}
    >
      <Icon aria-hidden />
      {showLabel && (copied ? "Copied" : label)}
    </Button>
  );
}
