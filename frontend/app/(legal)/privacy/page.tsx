import { SITE } from "@/lib/site";

export const metadata = { title: "Privacy policy · Harness" };

export default function PrivacyPage() {
  return (
    <>
      <h1>Privacy policy</h1>
      <p className="text-sm text-slate-500">Last updated {SITE.updated}</p>
      <p>
        {SITE.name} is run by {SITE.operator}. This page explains what we store about you, why, who else handles
        it and how to delete it.
      </p>

      <h2>What we store</h2>
      <ul>
        <li><strong>Account:</strong> your name, email and a hashed password, for signing in.</li>
        <li><strong>Business profile:</strong> niche, audience, offers, competitors and the other details you enter.</li>
        <li><strong>AI API keys and Telegram bot token:</strong> encrypted (AES-256-GCM). They are decrypted only to run your research or send your messages, and are never shown again in full, including to us in the dashboard.</li>
        <li><strong>Your requests and results:</strong> the questions you ask, reports, findings with their sources, your 👍/👎 feedback and the cost of each request.</li>
        <li><strong>Telegram:</strong> your bot&apos;s username and the chat id it answers. We don&apos;t read other chats. Messages from anyone except you get a fixed reply and are not stored.</li>
      </ul>

      <h2>Why</h2>
      <p>
        Only to provide the service: research your niche, remember what you already know so you get only what&apos;s
        new, send results to you, enforce your spend limit and fix problems. We don&apos;t sell your data, show
        ads, or use your data to train AI models.
      </p>

      <h2>Who else handles it</h2>
      <ul>
        <li><strong>Neon</strong> (database, sign-in and file storage, on AWS in the United States).</li>
        <li><strong>The AI provider you choose</strong> (Anthropic, OpenAI, Groq or Google), under your own key and its terms. Your profile and question are sent to it to do the research.</li>
        <li><strong>Telegram</strong>, to deliver messages to your bot.</li>
        <li><strong>Our hosting and error-monitoring providers</strong>, which run the app. Error reports contain technical details only, never your keys, messages or reports; when an error happens on a page, a short screen recording with all text and inputs hidden may be included.</li>
      </ul>
      <p>Research reads public web pages. We don&apos;t log in to any site on your behalf.</p>

      <h2>Cookies</h2>
      <p>One sign-in cookie, needed to keep you signed in. No tracking or advertising cookies.</p>

      <h2>How long we keep it, and deleting it</h2>
      <p>
        We keep your data while you have an account. Settings → Account → Delete account removes your profile,
        keys, bot, reports and files at once. Copies in our backups and the database&apos;s restore history
        expire within 30 days.
      </p>

      <h2>Your rights</h2>
      <p>
        You can see and correct your data in the dashboard, delete it at any time, or ask us for a copy or with any
        question or complaint{SITE.email ? <> at <a href={`mailto:${SITE.email}`}>{SITE.email}</a></> : null}. We
        answer within 30 days.
      </p>

      <h2>Changes</h2>
      <p>If we change this policy in a way that matters, we&apos;ll tell you by email before it applies.</p>
    </>
  );
}
