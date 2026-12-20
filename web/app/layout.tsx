import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Shell } from "@/components/Shell";
import { BRAND } from "@/lib/brand";
import { PrefsProvider, prefsBootScript } from "@/lib/prefs";
import { SessionProvider } from "@/lib/session";
// Self-hosted, OFL-licensed fonts (no third-party font requests at runtime).
import "@fontsource-variable/inter/wght.css";
import "@fontsource/ibm-plex-sans-arabic/arabic-400.css";
import "@fontsource/ibm-plex-sans-arabic/arabic-600.css";
import "@fontsource/ibm-plex-sans-arabic/arabic-700.css";
import "./globals.css";

export const metadata: Metadata = {
  title: `${BRAND} — evidence-based website QA and passive defense`,
  description: "Real-browser QA with verified evidence, hard budget and scope limits, and passive monitoring of domains you own.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" dir="ltr" data-palette="ironeye" suppressHydrationWarning>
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
