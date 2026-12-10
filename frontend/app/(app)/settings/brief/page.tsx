import { Suspense } from "react";

import { PageHeader, Skeleton } from "@/components/ui";
import { backend } from "@/lib/backend";
import type { Schedule } from "@/lib/types";

import { BriefForm } from "./brief-form";

export const metadata = { title: "Weekly brief · Harness" };

async function Loaded() {
  return <BriefForm schedule={await backend<Schedule>("/api/schedule")} />;
}

export default function BriefPage() {
  return (
    <>
      <PageHeader
        title="Weekly brief"
        description="Every week, without asking: what changed in your niche, sent to Telegram and saved in Reports."
      />
      <Suspense fallback={<Skeleton lines={4} />}>
        <Loaded />
      </Suspense>
    </>
  );
}
