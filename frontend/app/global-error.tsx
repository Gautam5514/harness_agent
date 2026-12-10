"use client";

import * as Sentry from "@sentry/nextjs";
import { useEffect } from "react";

import "./globals.css";

// Last-resort boundary: the root layout itself failed.
export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    Sentry.captureException(error);
  }, [error]);
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col items-center justify-center bg-slate-50 text-center text-slate-900">
        <h1 className="text-2xl font-semibold">Something went wrong</h1>
        <p className="mt-2 text-sm text-slate-500">We&apos;ve been told about it. Please try again.</p>
        <button onClick={reset} className="mt-6 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white">
          Try again
        </button>
      </body>
    </html>
  );
}
