import { auth } from "@/lib/auth/server";

// Every page needs a signed-in coach except the landing page, the legal pages and
// the auth pages (/auth/* and /api/auth are public by default).
export default auth.middleware({
  loginUrl: "/auth/sign-in",
  publicRoutes: ["/", "/terms", "/privacy", "/costs"],
});

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
