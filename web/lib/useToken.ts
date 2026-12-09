"use client";

import { useEffect, useState } from "react";

/**
 * The `token` query parameter from an emailed link, read on the client only. The address bar is then
 * cleaned so the token does not linger in history (Referrer-Policy is no-referrer as well).
 */
export function useToken(): string | null | undefined {
  const [token, setToken] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    const url = new URL(window.location.href);
    const value = url.searchParams.get("token");
    setToken(value);
    if (value) {
      url.searchParams.delete("token");
      window.history.replaceState(null, "", url.pathname + url.search);
    }
  }, []);
  return token;
}
