import React from "react";
import { cn } from "../../lib/utils";

export function Badge({ className, variant = "default", ...props }) {
  const variants = {
    default:
      "bg-zinc-900 border border-zinc-800 text-zinc-300 font-mono text-xs px-2 py-0.5 rounded-sm",
    match:
      "bg-emerald-950 border border-emerald-800 text-emerald-300 font-mono text-xs px-2 py-0.5 rounded-sm",
    watchlist:
      "bg-yellow-950 border border-yellow-700 text-yellow-300 font-mono text-xs px-2 py-0.5 rounded-sm",
    alert:
      "bg-red-950 border border-red-800 text-red-300 font-mono text-xs px-2 py-0.5 rounded-sm",
  };
  return <span className={cn(variants[variant], className)} {...props} />;
}
