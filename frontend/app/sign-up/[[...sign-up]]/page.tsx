import { SignUp } from "@clerk/nextjs";

import { AuthPage } from "@/components/auth-page";

export const metadata = { title: "Sign up — Retrivo AI" };

export default function SignUpPage() {
  return (
    <AuthPage>
      <SignUp />
    </AuthPage>
  );
}
