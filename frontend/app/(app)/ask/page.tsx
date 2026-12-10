import { PageHeader } from "@/components/ui";

import { AskForm } from "./ask-form";

export const metadata = { title: "Ask research · Harness" };

export default function AskPage() {
  return (
    <>
      <PageHeader title="Ask research" description="Runs on your own AI key. Every finding comes with its source." />
      <AskForm />
    </>
  );
}
