import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "IronEye — every flaw, seen. Every finding, proven.",
  description:
    "IronEye drives a real, isolated browser through your website, keeps evidence for every finding, and watches verified domains passively, inside hard limits on scope, time and spend.",
};

export default function WelcomeLayout({ children }: { children: ReactNode }) {
  return children;
}
