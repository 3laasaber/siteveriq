import { createHash, timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";

/**
 * Preview gate. When SITEVERIQ_PREVIEW_PASSWORD is set (preview/staging deployments), every request (pages,
 * assets and the /api rewrite) needs HTTP Basic credentials with that password, and nothing is indexed.
 * Unset in development, tests and production, where this proxy does nothing.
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

export function proxy(request: NextRequest) {
  const password = process.env.SITEVERIQ_PREVIEW_PASSWORD;
  if (!password) return NextResponse.next();
  if (!authorized(request.headers.get("authorization"), password)) {
    return new NextResponse("Preview access requires a password.", {
      status: 401,
      headers: {
        "WWW-Authenticate": 'Basic realm="SiteVeriq preview", charset="UTF-8"',
        "X-Robots-Tag": "noindex, nofollow",
        "Cache-Control": "no-store",
      },
    });
  }
  const res = NextResponse.next();
  res.headers.set("X-Robots-Tag", "noindex, nofollow");
  return res;
}
