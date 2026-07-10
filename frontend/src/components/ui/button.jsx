import React from "react";
import { cn } from "../../lib/utils";

export const Button = React.forwardRef(function Button(
  { className, variant = "primary", size = "md", asChild, ...props },
  ref,
) {
  const base =
    "inline-flex items-center justify-center gap-2 rounded-sm text-sm font-medium " +
    "transition-colors duration-150 focus:outline-none focus-visible:ring-1 " +
    "focus-visible:ring-zinc-300 disabled:opacity-50 disabled:pointer-events-none";
  const variants = {
    primary: "bg-white text-black hover:bg-zinc-200 hover:text-black",
    secondary:
      "border border-zinc-700 bg-transparent text-zinc-100 hover:bg-zinc-800 hover:text-white",
    ghost: "bg-transparent text-zinc-300 hover:bg-zinc-800 hover:text-white",
    danger:
      "border border-red-900 bg-transparent text-red-300 hover:bg-red-950 hover:text-red-100",
  };
  const sizes = {
    sm: "h-8 px-3 text-xs",
    md: "h-9 px-4",
    lg: "h-10 px-5",
    icon: "h-9 w-9",
  };
  return (
    <button
      ref={ref}
      className={cn(base, variants[variant], sizes[size], className)}
      {...props}
    />
  );
});
