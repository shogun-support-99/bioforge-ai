import * as React from "react";
import { cn } from "@/lib/utils";

export function BorderBeam({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn("border-beam rounded-xl", className)}>{children}</div>;
}
