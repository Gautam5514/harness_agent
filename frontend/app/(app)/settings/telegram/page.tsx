import { Suspense } from "react";

import { PageHeader, Skeleton } from "@/components/ui";
import { backend } from "@/lib/backend";
import type { BotInfo } from "@/lib/types";

import { Telegram } from "./telegram";

export const metadata = { title: "Telegram · Harness" };

async function Loaded() {
  return <Telegram bot={await backend<BotInfo>("/api/bot")} />;
}

export default function TelegramPage() {
  return (
    <>
      <PageHeader title="Telegram" description="Ask your assistant from your phone." />
      <Suspense fallback={<Skeleton lines={4} />}>
        <Loaded />
      </Suspense>
    </>
  );
}
