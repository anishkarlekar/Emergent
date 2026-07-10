import React from "react";
import { cn } from "../../lib/utils";

// Card — light green box with black text.
export function Card({ className, tone = "green", ...props }) {
  const tones = {
    green:
      "bg-green-soft/70 border-green-border text-ink shadow-sm",
    lavender:
      "bg-lavender-soft/60 border-lavender text-ink shadow-sm",
    plain:
      "bg-white border-green-border/50 text-ink",
  };
  return (
    <div
      className={cn(
        "border rounded-card p-6 backdrop-blur-[2px]",
        tones[tone],
        className,
      )}
      {...props}
    />
  );
}
