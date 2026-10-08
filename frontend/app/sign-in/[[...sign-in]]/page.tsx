import { SignIn } from "@clerk/nextjs";

import { AuthPage } from "@/components/auth-page";

export const metadata = { title: "Sign in — Retrivo AI" };

export default function SignInPage() {
  return (
    <AuthPage>
      <SignIn />
    </AuthPage>
  );
}
