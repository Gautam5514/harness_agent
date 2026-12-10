import "server-only";

import { createNeonAuth } from "@neon/auth/next/server";
import { connection } from "next/server";

// One instance for the whole app: route handler, proxy, server components, actions.
export const auth = createNeonAuth({
  baseUrl: process.env.NEON_AUTH_BASE_URL!,
  cookies: { secret: process.env.NEON_AUTH_COOKIE_SECRET! },
});

/**
 * Wait for a real user request before touching the session or the backend.
 * During build prerendering and runtime prefetches Next stops here quietly,
 * instead of the SDK starting a fetch that gets cancelled (and logged as an error).
 */
export async function requestTime() {
  await connection();
}

export async function getSession() {
  await requestTime();
  return auth.getSession();
}
