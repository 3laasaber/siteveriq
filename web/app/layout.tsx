import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Shell } from "@/components/Shell";
import { PrefsProvider, prefsBootScript } from "@/lib/prefs";
import { SessionProvider } from "@/lib/session";
// Self-hosted, OFL-licensed fonts (no third-party font requests at runtime).
import "@fontsource-variable/inter/wght.css";
import "@fontsource-variable/jetbrains-mono/wght.css";
import "@fontsource/ibm-plex-sans-arabic/arabic-400.css";
import "@fontsource/ibm-plex-sans-arabic/arabic-600.css";
import "@fontsource/ibm-plex-sans-arabic/arabic-700.css";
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
    <html lang="en" dir="ltr" data-palette="iron" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: prefsBootScript }} />
      </head>
      <body>
        <PrefsProvider>
          {/* The shell persists across navigations; only page content re-enters. */}
          <SessionProvider>
            <Shell>{children}</Shell>
          </SessionProvider>
        </PrefsProvider>
      </body>
    </html>
  );
}
