import React from "react";
import { cn } from "../../lib/utils";

// Input — olive background with white text (per user's brief).
export const Input = React.forwardRef(function Input(
  { className, type = "text", ...props },
  ref,
) {
  return (
    <input
      ref={ref}
      type={type}
      className={cn(
        "flex h-10 w-full rounded-md bg-olive text-white",
        "px-4 py-2 text-sm placeholder:text-white/60",
        "border border-olive-deep",
        "focus:outline-none focus:ring-2 focus:ring-olive-light/70 focus:border-olive-light",
        "disabled:opacity-50 transition-colors duration-150",
        className,
      )}
      {...props}
    />
  );
});
