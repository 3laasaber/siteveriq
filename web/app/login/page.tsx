"use client";

import { AuthForm } from "@/components/AuthForm";
import { SignedOut } from "@/components/SignedOut";
import { useLocal } from "@/lib/local";

export default function LoginPage() {
  const local = useLocal();
  return local ? <SignedOut /> : <AuthForm mode="login" />;
}
