import type { Metadata } from "next";
import type { ReactNode } from "react";
import { PrefsProvider, prefsBootScript } from "@/lib/prefs";
import { Header } from "./header";
import "./globals.css";

export const metadata: Metadata = {
  title: "SiteVeriq — evidence-based website QA",
  description: "Adaptive, evidence-based functional QA with hard budget and scope controls.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" dir="ltr" data-theme="system" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: prefsBootScript }} />
      </head>
      <body>
        <PrefsProvider>
          <Header />
          <main id="main" tabIndex={-1}>
            {children}
          </main>
        </PrefsProvider>
      </body>
    </html>
  );
}
