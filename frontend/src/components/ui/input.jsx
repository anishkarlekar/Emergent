import React from "react";
import { cn } from "../../lib/utils";

export const Input = React.forwardRef(function Input(
  { className, type = "text", ...props },
  ref,
) {
  return (
    <input
      ref={ref}
      type={type}
      className={cn(
        "flex h-9 w-full rounded-sm border border-zinc-800 bg-zinc-950",
        "px-3 py-2 text-sm text-white placeholder:text-zinc-600",
        "focus:outline-none focus:ring-1 focus:ring-zinc-400 focus:border-zinc-500",
        "disabled:opacity-50",
        className,
      )}
      {...props}
    />
  );
});
