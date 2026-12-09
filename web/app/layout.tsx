import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Shell } from "@/components/Shell";
import { PrefsProvider, prefsBootScript } from "@/lib/prefs";
import "./globals.css";

export const metadata: Metadata = {
  title: "SiteVeriq — evidence-based website QA",
  description: "Evidence-based functional QA with hard budget and scope controls.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" dir="ltr" data-palette="forest" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: prefsBootScript }} />
      </head>
      <body>
        <PrefsProvider>
          {/* The shell persists across navigations; only page content re-enters. */}
          <Shell>{children}</Shell>
        </PrefsProvider>
      </body>
    </html>
  );
}
