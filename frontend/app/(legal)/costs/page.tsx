import Link from "next/link";

export const metadata = { title: "How costs work · Harness" };

export default function CostsPage() {
  return (
    <>
      <h1>How costs work</h1>
      <p>
        Harness uses <strong>your own AI key</strong> (Anthropic, OpenAI, Groq or Gemini). The AI provider bills you
        directly for what your research uses. We never add a margin to it and never see your card.
      </p>

      <h2>What one research costs</h2>
      <table>
        <thead><tr><th>Request</th><th>Typical cost on your key</th></tr></thead>
        <tbody>
          <tr><td>A question (“Is the 75 Hard trend dying?”)</td><td>$0.10 – $0.30</td></tr>
          <tr><td>Weekly brief (what changed in your niche)</td><td>$0.15 – $0.30</td></tr>
          <tr><td>Competitor research</td><td>$0.15 – $0.40</td></tr>
        </tbody>
      </table>
      <p>
        The cost depends on how many web pages are searched and read. Every result shows exactly what it cost, in
        Telegram and on the report page.
      </p>

      <h2>A typical month</h2>
      <p>
        4 weekly briefs + 15 questions ≈ <strong>$3 – $8</strong> on your AI key. Light use is under $2.
      </p>

      <h2>You stay in control</h2>
      <ul>
        <li><strong>Daily limit:</strong> research stops for the day when your limit is reached ($2 by default). Change it in Settings → Account.</li>
        <li><strong>One request at a time,</strong> and at most 3 waiting, so a typo can&apos;t start a run of jobs.</li>
        <li><strong>Provider limit:</strong> also set a monthly spend limit in your AI provider&apos;s console. That is the hard stop, even outside Harness.</li>
        <li><strong>Remove your key</strong> any time in Settings → API keys. Nothing runs without it.</li>
      </ul>

      <h2>Your Harness plan</h2>
      <p>
        Any Harness subscription is separate from your AI cost and is shown before you pay. See the{" "}
        <Link href="/terms">Terms</Link>.
      </p>
    </>
  );
}
