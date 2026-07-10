import React from "react";
import { cn } from "../../lib/utils";

export const Button = React.forwardRef(function Button(
  { className, variant = "primary", size = "md", ...props },
  ref,
) {
  const base =
    "inline-flex items-center justify-center gap-2 rounded-pill text-sm font-semibold " +
    "transition-all duration-150 focus:outline-none focus-visible:ring-2 " +
    "focus-visible:ring-olive/40 disabled:opacity-50 disabled:pointer-events-none " +
    "shadow-sm hover:shadow";
  const variants = {
    primary:
      "bg-green text-ink border border-green-border hover:bg-green-deep hover:text-white",
    secondary:
      "bg-green-soft text-ink border border-green-border/60 hover:bg-green",
    ghost:
      "bg-transparent text-olive hover:bg-green-soft",
    danger:
      "bg-pink-soft text-magenta-deep border border-magenta-soft hover:bg-magenta hover:text-white",
    olive:
      "bg-olive text-white border border-olive-deep hover:bg-olive-deep",
    magenta:
      "bg-magenta text-white border border-magenta-deep hover:bg-magenta-deep",
    pastelGreen:
      "bg-pastel-green text-ink border border-green-border hover:bg-green",
  };
  const sizes = {
    sm: "h-8 px-4 text-xs",
    md: "h-10 px-5",
    lg: "h-12 px-7 text-base",
    icon: "h-9 w-9 !px-0",
  };
  return (
    <button
      ref={ref}
      className={cn(base, variants[variant], sizes[size], className)}
      {...props}
    />
  );
});
