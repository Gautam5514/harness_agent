import { Suspense } from "react";

import { PageHeader, Skeleton } from "@/components/ui";
import { backend } from "@/lib/backend";
import type { KeyHint } from "@/lib/types";

import { Keys } from "./keys";

export const metadata = { title: "API keys · Harness" };

async function Loaded() {
  return <Keys keys={await backend<KeyHint[]>("/api/keys")} />;
}

export default function KeysPage() {
  return (
    <>
      <PageHeader title="API keys" description="Research runs on your own AI account." />
      <Suspense fallback={<Skeleton lines={4} />}>
        <Loaded />
      </Suspense>
    </>
  );
}
