import { signUp } from "@/app/auth/actions";
import { AuthForm } from "@/components/auth-form";

export const metadata = { title: "Create account · Harness" };

export default function SignUpPage() {
  return <AuthForm mode="sign-up" action={signUp} />;
}
