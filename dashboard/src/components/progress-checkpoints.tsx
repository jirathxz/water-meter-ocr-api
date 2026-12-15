import { CheckCircle2, Circle, Loader2, XCircle } from "lucide-react";

import { cn } from "@/lib/utils";

export type CheckpointStatus = "pending" | "active" | "done" | "error";

export interface CheckpointStep {
  id: string;
  label: string;
  detail?: string;
  status: CheckpointStatus;
}

export interface ProgressCheckpointsProps {
  title: string;
  percent: number;
  currentText?: string;
  steps: CheckpointStep[];
  className?: string;
}

export function ProgressCheckpoints({
  title,
  percent,
  currentText,
  steps,
  className,
}: ProgressCheckpointsProps) {
  const clamped = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
  const hasError = steps.some((s) => s.status === "error");
  const isComplete = !hasError && clamped >= 100;

  return (
    <div className={cn("rounded-lg bg-muted/40 p-3.5 space-y-3", className)}>
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="text-xs font-medium text-foreground truncate">{title}</div>
          {currentText && (
            <div className="text-[11px] text-muted-foreground truncate mt-0.5 num">
              {currentText}
            </div>
          )}
        </div>
        <div className="shrink-0 text-xs font-semibold num text-foreground">
          {Math.round(clamped)}%
        </div>
      </div>

      <div
        className="h-1.5 w-full overflow-hidden rounded-full bg-muted"
        role="progressbar"
        aria-valuenow={Math.round(clamped)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={cn(
            "h-full rounded-full transition-all duration-300 ease-out",
            hasError
              ? "bg-destructive"
              : isComplete
                ? "bg-emerald-600 dark:bg-emerald-500"
                : "bg-primary",
          )}
          style={{ width: `${clamped}%` }}
        />
      </div>

      <div className="grid gap-1.5">
        {steps.map((step) => {
          const isActive = step.status === "active";
          const isDone = step.status === "done";
          const isErr = step.status === "error";

          return (
            <div
              key={step.id}
              className={cn(
                "flex items-start gap-2 rounded-md px-2 py-1 text-xs transition-colors",
                isActive && "bg-background/80 text-foreground",
                isDone && "text-foreground/85",
                step.status === "pending" && "text-muted-foreground",
                isErr && "bg-destructive/10 text-destructive",
              )}
            >
              <span className="mt-0.5 shrink-0">
                {isDone && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />}
                {isActive && <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />}
                {isErr && <XCircle className="h-3.5 w-3.5 text-destructive" />}
                {step.status === "pending" && <Circle className="h-3.5 w-3.5 text-muted-foreground/50" />}
              </span>
              <div className="min-w-0 flex-1 flex items-baseline justify-between gap-2">
                <span className={cn("truncate", isActive && "font-medium")}>{step.label}</span>
                {step.detail && (
                  <span className="shrink-0 text-[11px] text-muted-foreground truncate max-w-[55%] num">
                    {step.detail}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
