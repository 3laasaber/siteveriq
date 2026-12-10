import type { NextConfig } from "next";

const api = process.env.SITEVERIQ_API_URL ?? "http://127.0.0.1:8000";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const config: NextConfig = {
  // A separate output directory lets the test suite build and serve without touching a running local stack.
  distDir: process.env.SITEVERIQ_NEXT_DIST ?? ".next",
  poweredByHeader: false,
  reactStrictMode: true,
  // The browser talks only to this origin; the API base URL stays server-side.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default config;
