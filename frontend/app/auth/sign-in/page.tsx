import { signIn } from "@/app/auth/actions";
import { AuthForm } from "@/components/auth-form";

export const metadata = { title: "Sign in · Harness" };

export default function SignInPage() {
  return <AuthForm mode="sign-in" action={signIn} />;
}
