import React from "react";
import { cn } from "../../lib/utils";

export function Badge({ className, variant = "default", ...props }) {
  const variants = {
    default:
      "bg-white border border-green-border text-ink font-mono text-[11px] px-2 py-0.5 rounded-pill",
    match:
      "bg-green text-ink border border-green-border font-mono text-[11px] px-2 py-0.5 rounded-pill",
    watchlist:
      "bg-magenta text-white border border-magenta-deep font-mono text-[11px] px-2 py-0.5 rounded-pill",
    alert:
      "bg-pink-soft border border-magenta-soft text-magenta-deep font-mono text-[11px] px-2 py-0.5 rounded-pill",
    olive:
      "bg-olive text-white border border-olive-deep font-mono text-[11px] px-2 py-0.5 rounded-pill",
    lavender:
      "bg-lavender text-white border border-lavender-deep font-mono text-[11px] px-2 py-0.5 rounded-pill",
  };
  return <span className={cn(variants[variant], className)} {...props} />;
}
