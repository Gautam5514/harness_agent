// Who runs the service, for the Terms and Privacy pages. Set in .env.local / Vercel.
export const SITE = {
  name: "Harness",
  operator: process.env.LEGAL_ENTITY_NAME || "the operator of Harness",
  email: process.env.SUPPORT_EMAIL || "",
  updated: "10 December 2026",
};
