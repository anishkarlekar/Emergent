import React from "react";
import { cn } from "../../lib/utils";

export function Card({ className, ...props }) {
  return (
    <div
      className={cn(
        "border border-zinc-800 bg-[#121214] rounded-sm p-5",
        className,
      )}
      {...props}
    />
  );
}
