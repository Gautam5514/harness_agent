"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/components/ui";

const LINKS = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/ask", label: "Ask research" },
  { href: "/reports", label: "Reports" },
];
const SETTINGS = [
  { href: "/settings/profile", label: "Business profile" },
  { href: "/settings/keys", label: "API keys" },
  { href: "/settings/telegram", label: "Telegram" },
  { href: "/settings/brief", label: "Weekly brief" },
  { href: "/settings/account", label: "Account" },
];

/** Highlights the current page; usePathname() needs a Suspense boundary (see layout). */
export function Nav() {
  return <NavLinks path={usePathname()} />;
}

/** Same links without highlighting: the static fallback while the path streams in. */
export function NavLinks({ path = "" }: { path?: string }) {
  const item = (l: { href: string; label: string }) => (
    <Link
      key={l.href}
      href={l.href}
      className={cn(
        "block rounded-lg px-3 py-2 text-sm font-medium",
        path && (path === l.href || path.startsWith(l.href + "/"))
          ? "bg-indigo-50 text-indigo-700"
          : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
      )}
    >
      {l.label}
    </Link>
  );
  return (
    <nav className="flex flex-col gap-1">
      {LINKS.map(item)}
      <p className="mt-6 mb-1 px-3 text-xs font-semibold uppercase tracking-wide text-slate-400">Settings</p>
      {SETTINGS.map(item)}
    </nav>
  );
}
