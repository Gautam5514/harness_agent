import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center text-center">
      <p className="text-sm font-semibold text-indigo-600">404</p>
      <h1 className="mt-2 text-2xl font-semibold">Not found</h1>
      <p className="mt-2 text-sm text-slate-500">This page doesn&apos;t exist, or it belongs to another account.</p>
      <Link href="/dashboard" className="mt-6 text-sm font-medium text-indigo-600 hover:underline">Back to dashboard</Link>
    </div>
  );
}
