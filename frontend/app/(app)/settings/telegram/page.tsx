import { Suspense } from "react";

import { PageHeader, Skeleton } from "@/components/ui";
import { backend } from "@/lib/backend";
import { qrSvg } from "@/lib/qr";
import type { BotInfo } from "@/lib/types";

import { Telegram } from "./telegram";

export const metadata = { title: "Telegram · Harness" };

async function Loaded() {
  const [bot, setup] = await Promise.all([
    backend<BotInfo>("/api/bot"),
    backend<{ one_tap: boolean }>("/api/bot/setup"),
  ]);
  const pairingQr = bot && !bot.paired && bot.pairing_link ? await qrSvg(bot.pairing_link) : null;
  return <Telegram bot={bot} oneTap={setup.one_tap} pairingQr={pairingQr} />;
}

export default function TelegramPage() {
  return (
    <>
      <PageHeader title="Telegram" description="Your private research assistant, on your phone." />
      <Suspense fallback={<Skeleton lines={6} />}>
        <Loaded />
      </Suspense>
    </>
  );
}
