"use client";

import { useTransition } from "react";

import { setFeedback } from "@/app/(app)/actions";
import { cn } from "@/components/ui";

export function Feedback({ id, value }: { id: number; value: "useful" | "wrong" | null }) {
  const [pending, start] = useTransition();
  const button = (v: "useful" | "wrong", label: string) => (
    <button
      type="button"
      disabled={pending}
      onClick={() => start(() => setFeedback(id, value === v ? null : v))}
      className={cn(
        "rounded-md px-2 py-1 text-xs font-medium ring-1 ring-inset",
        value === v
          ? v === "useful" ? "bg-emerald-50 text-emerald-700 ring-emerald-600/30" : "bg-red-50 text-red-700 ring-red-600/30"
          : "text-slate-500 ring-slate-200 hover:bg-slate-50",
      )}
    >
      {label}
    </button>
  );
  return (
    <div className="flex gap-2">
      {button("useful", "👍 Useful")}
      {button("wrong", "👎 Wrong")}
    </div>
  );
}
