import { createHash, randomBytes, timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";

/**
 * Preview gate. When SITEVERIQ_PREVIEW_PASSWORD is set (preview/staging deployments), every request (pages,
 * assets and the /api rewrite) needs HTTP Basic credentials with that password, and nothing is indexed.
 * Unset in development, tests and production, where this proxy only adds the security headers of each page.
 */
function digest(value: string): Buffer {
  return createHash("sha256").update(value, "utf8").digest();
}

function authorized(header: string | null, password: string): boolean {
  if (!header?.startsWith("Basic ")) return false;
  let decoded = "";
  try {
    decoded = Buffer.from(header.slice(6), "base64").toString("utf8");
  } catch {
    return false;
  }
  const given = decoded.slice(decoded.indexOf(":") + 1);
  return timingSafeEqual(digest(given), digest(password));
}

/**
 * Pages run only their own scripts: Next.js puts the number that this request gets on each of them. The /api answers
 * bring a policy of their own. Styles stay open to inline ones because React writes style attributes.
 */
function policy(nonce: string): string {
  const dev = process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : "";
  return [
    "default-src 'self'", `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev}`, "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:", "object-src 'none'", "base-uri 'none'", "form-action 'self'", "frame-ancestors 'none'",
  ].join("; ");
}

function pass(request: NextRequest): NextResponse {
  let res: NextResponse;
  if (/^\/(api|_next)\//.test(request.nextUrl.pathname)) res = NextResponse.next();
  else {
    const csp = policy(randomBytes(16).toString("base64"));
    const headers = new Headers(request.headers);
    headers.set("Content-Security-Policy", csp);
    res = NextResponse.next({ request: { headers } });
    res.headers.set("Content-Security-Policy", csp);
  }
  if (request.headers.get("x-forwarded-proto") === "https") res.headers.set("Strict-Transport-Security", "max-age=31536000");
  return res;
}

export function proxy(request: NextRequest) {
  const password = process.env.SITEVERIQ_PREVIEW_PASSWORD;
  if (!password) return pass(request);
  if (!authorized(request.headers.get("authorization"), password)) {
    return new NextResponse("Preview access requires a password.", {
      status: 401,
      headers: {
        "WWW-Authenticate": 'Basic realm="IronEye preview", charset="UTF-8"',
        "X-Robots-Tag": "noindex, nofollow",
        "Cache-Control": "no-store",
      },
    });
  }
  const res = pass(request);
  res.headers.set("X-Robots-Tag", "noindex, nofollow");
  return res;
}
