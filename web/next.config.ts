import type { NextConfig } from "next";

const api = process.env.SITEVERIQ_API_URL ?? "http://127.0.0.1:8000";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const config: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  // No copy of the page's preloads in a Link header: with the font asked for twice, a reload in WebKit (Safari) now and then never ended.
  reactMaxHeadersLength: 0,
  // A local model can stay quiet for a while before its first word, and a PDF takes a few seconds.
  experimental: { proxyTimeout: 180_000 },
  // The browser talks only to this origin; the API base URL stays server-side.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
  async headers() {
    return [
      { source: "/:path*", headers: securityHeaders },
      // They never change under the same name, and asking again on every page is what the reload waited for.
      { source: "/fonts/:file*", headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }] },
    ];
  },
};

export default config;
