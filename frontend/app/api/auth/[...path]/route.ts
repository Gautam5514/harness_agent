import { auth } from "@/lib/auth/server";

// Proxies sign-in, sign-up, sessions and tokens to Neon Auth.
export const { GET, POST, PUT, DELETE, PATCH } = auth.handler();
