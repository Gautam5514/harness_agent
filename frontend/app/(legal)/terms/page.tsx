import Link from "next/link";

import { SITE } from "@/lib/site";

export const metadata = { title: "Terms of service · Harness" };

export default function TermsPage() {
  return (
    <>
      <h1>Terms of service</h1>
      <p className="text-sm text-slate-500">Last updated {SITE.updated}</p>
      <p>
        These terms are an agreement between you and {SITE.operator} for using {SITE.name}. By creating an account
        you accept them.
      </p>

      <h2>The service</h2>
      <p>
        {SITE.name} researches public web sources about your field and gives you a summary with links. It is a
        research aid, not professional, medical, legal or financial advice. Sources can be wrong or out of date:
        check the links before you act on anything, especially before publishing it.
      </p>

      <h2>Your account and keys</h2>
      <ul>
        <li>You must be at least 18 and give a real email. Keep your password private; you are responsible for activity on your account.</li>
        <li>You bring your own AI key. Its use is billed to you by your AI provider under its terms. See <Link href="/costs">how costs work</Link>.</li>
        <li>You connect your own Telegram bot and stay its owner.</li>
      </ul>

      <h2>Fair use</h2>
      <p>Don&apos;t use {SITE.name} to:</p>
      <ul>
        <li>break the law, or anyone&apos;s rights, including copyright and privacy;</li>
        <li>research, profile or track private individuals;</li>
        <li>send spam, or attack, overload or reverse-engineer the service.</li>
      </ul>
      <p>We may suspend accounts that do, after telling you why where we can.</p>

      <h2>Your content</h2>
      <p>
        Your profile, questions and reports are yours. You let us store and process them only to run the service
        for you, as described in the <Link href="/privacy">privacy policy</Link>.
      </p>

      <h2>Plans and payment</h2>
      <p>
        If you are on a paid plan, the price is shown before you pay, and you can cancel at any time; it ends at the
        close of the paid period. Pilot and trial accounts may be limited or ended with notice.
      </p>

      <h2>Availability and liability</h2>
      <p>
        We work to keep {SITE.name} running and your data safe, but the service is provided as is, without
        guarantees that it will always be available or error-free. To the extent the law allows, we are not
        liable for indirect losses, or for decisions you make based on research results, and our total liability
        is limited to what you paid us in the last 3 months.
      </p>

      <h2>Ending</h2>
      <p>
        You can delete your account at any time in Settings. We may end the service with 30 days&apos; notice by
        email.
      </p>

      <h2>Changes and contact</h2>
      <p>
        We&apos;ll email you before material changes to these terms take effect.
        {SITE.email ? <> Questions: <a href={`mailto:${SITE.email}`}>{SITE.email}</a>.</> : null}
      </p>
    </>
  );
}
