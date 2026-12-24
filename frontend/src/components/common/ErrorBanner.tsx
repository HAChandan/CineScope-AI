import { TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

interface ErrorBannerProps {
  title: string;
  message: string;
  action?: ReactNode;
}

export function ErrorBanner({ title, message, action }: ErrorBannerProps) {
  return (
    <Alert variant="destructive">
      <TriangleAlert aria-hidden />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>
        <p>{message}</p>
        {action && <div className="mt-2">{action}</div>}
      </AlertDescription>
    </Alert>
  );
}
