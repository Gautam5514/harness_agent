import { Suspense } from "react";

import { PageHeader, Skeleton } from "@/components/ui";
import { backend } from "@/lib/backend";
import type { Me } from "@/lib/types";

import { Account } from "./account";

export const metadata = { title: "Account · Harness" };

async function Loaded() {
  return <Account me={await backend<Me>("/api/me")} />;
}

export default function AccountPage() {
  return (
    <>
      <PageHeader title="Account" />
      <Suspense fallback={<Skeleton lines={4} />}>
        <Loaded />
      </Suspense>
    </>
  );
}
