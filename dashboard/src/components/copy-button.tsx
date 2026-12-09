import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { cn } from "@/lib/utils";

export function CopyButton({
  value,
  label = "Copied",
  className,
}: {
  value: string;
  label?: string;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);

  async function copy(event: React.MouseEvent) {
    event.stopPropagation();
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      toast.success(label, { description: value.length > 48 ? `${value.slice(0, 48)}…` : value });
      window.setTimeout(() => setCopied(false), 1200);
    } catch {
      toast.error("Could not copy to clipboard");
    }
  }

  return (
    <button
      onClick={copy}
      title="Copy"
      aria-label="Copy value"
      className={cn(
        "inline-grid h-4 w-4 place-items-center rounded text-muted-foreground opacity-0 transition-opacity",
        "hover:bg-accent hover:text-foreground group-hover/row:opacity-100 focus-visible:opacity-100",
        className,
      )}
    >
      {copied ? <Check className="h-3 w-3 text-ok" /> : <Copy className="h-3 w-3" />}
    </button>
  );
}