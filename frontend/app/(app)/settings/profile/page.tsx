import { Suspense } from "react";

import { PageHeader, Skeleton } from "@/components/ui";
import { backend } from "@/lib/backend";
import type { Profile } from "@/lib/types";

import { ProfileForm } from "./profile-form";

export const metadata = { title: "Business profile · Harness" };

async function Loaded() {
  const profile = await backend<Profile | null>("/api/profile");
  return <ProfileForm profile={profile} />;
}

export default function ProfilePage() {
  return (
    <>
      <PageHeader title="Business profile" description="The better this is, the more useful your research." />
      <Suspense fallback={<Skeleton lines={8} />}>
        <Loaded />
      </Suspense>
    </>
  );
}
