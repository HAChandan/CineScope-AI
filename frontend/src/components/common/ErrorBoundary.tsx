import { Component, type ErrorInfo, type ReactNode } from "react";
import { RotateCcw, TriangleAlert } from "lucide-react";

import { Button } from "@/components/ui/button";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

/** Top-level safety net: a render error shows this card instead of a blank screen. */
export class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Unhandled UI error", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div
        role="alert"
        className="flex min-h-svh items-center justify-center bg-background p-6"
      >
        <div className="max-w-md space-y-4 rounded-xl border bg-card p-6 text-card-foreground shadow-sm">
          <div className="flex items-center gap-2 font-medium">
            <TriangleAlert className="size-5 text-destructive" aria-hidden />
            Something went wrong
          </div>
          <p className="text-sm text-muted-foreground">
            The page hit an unexpected error. Reloading usually fixes it; your
            conversations are saved on the server.
          </p>
          <pre className="max-h-32 overflow-auto rounded-md bg-muted p-2 text-xs">
            {this.state.error.message}
          </pre>
          <Button onClick={() => window.location.reload()}>
            <RotateCcw aria-hidden />
            Reload
          </Button>
        </div>
      </div>
    );
  }
}
