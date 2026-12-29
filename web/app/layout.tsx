import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";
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
  title: `${BRAND} — find your site's faults before your customers do`,
  description: "An owl that walks your website in a real browser and shows every fault with its picture and how to fix it.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  // Set for this request in proxy.ts. Reading it also makes every page render per request, which the number needs.
  const nonce = (await headers()).get("content-security-policy")?.match(/'nonce-([^']+)'/)?.[1];
  return (
    <html lang="en" dir="ltr" data-palette="owl" suppressHydrationWarning>
      <head>
        {/* Asked for at once, and used only if there in time (font-display: optional): text never changes its size under the reader's pointer. */}
        {["arabic", "latin"].map((s) => (
          <link key={s} rel="preload" as="font" type="font/woff2" crossOrigin="anonymous" href={`/fonts/baloo-bhaijaan-2-${s}-wght-normal.woff2`} />
        ))}
        <script nonce={nonce} suppressHydrationWarning dangerouslySetInnerHTML={{ __html: prefsBootScript }} />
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
