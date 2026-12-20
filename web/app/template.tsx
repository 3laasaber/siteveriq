import type { ReactNode } from "react";

// Re-mounted on every navigation: short entrance for page content only.
export default function Template({ children }: { children: ReactNode }) {
  return <div className="page-enter">{children}</div>;
}
