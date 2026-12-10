import Link from "next/link";
import { Suspense } from "react";

import { signOut } from "@/app/auth/actions";
import { Nav, NavLinks } from "@/components/nav";
import { getSession } from "@/lib/auth/server";

// Signed-in area. proxy.ts already redirects signed-out visitors to /auth/sign-in;
// each page still gets its data through the backend, which checks the JWT again.

async function UserBox() {
  const { data: session } = await getSession();
  const user = session?.user;
  return (
    <div className="border-t border-slate-200 pt-4">
      <p className="truncate text-sm font-medium text-slate-900">{user?.name || "Coach"}</p>
      <p className="truncate text-xs text-slate-500">{user?.email}</p>
      <form action={signOut} className="mt-3">
        <button className="text-xs font-medium text-slate-500 hover:text-slate-900">Sign out</button>
      </form>
    </div>
  );
}

export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-60 shrink-0 flex-col justify-between border-r border-slate-200 bg-white p-4">
        <div>
          <Link href="/dashboard" className="mb-8 block px-3 text-lg font-semibold">Harness</Link>
          <Suspense fallback={<NavLinks />}>
            <Nav />
          </Suspense>
        </div>
        <Suspense fallback={<div className="h-16" />}>
          <UserBox />
        </Suspense>
      </aside>
      <main className="mx-auto w-full max-w-4xl flex-1 px-8 py-10">{children}</main>
    </div>
  );
}
