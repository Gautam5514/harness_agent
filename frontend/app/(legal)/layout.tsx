import Link from "next/link";
import type { ReactNode } from "react";

import { SITE } from "@/lib/site";

export default function LegalLayout({ children }: { children: ReactNode }) {
  return (
    <div className="mx-auto max-w-2xl px-6 py-12">
      <Link href="/" className="text-sm font-semibold text-indigo-600">← {SITE.name}</Link>
      <article className="legal mt-8 text-[15px] leading-7 text-slate-700">{children}</article>
      <footer className="mt-12 flex gap-4 border-t border-slate-200 pt-6 text-sm text-slate-500">
        <Link href="/terms" className="hover:text-slate-800">Terms</Link>
        <Link href="/privacy" className="hover:text-slate-800">Privacy</Link>
        <Link href="/costs" className="hover:text-slate-800">How costs work</Link>
        {SITE.email && <a href={`mailto:${SITE.email}`} className="hover:text-slate-800">{SITE.email}</a>}
      </footer>
    </div>
  );
}
