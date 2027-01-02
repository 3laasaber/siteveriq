"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { SignedOut } from "@/components/SignedOut";
import { api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";

/** Where the icon on the customer's computer leads: it brings a code for one sign-in behind the #, which no server log ever sees. */
export default function OpenPage() {
  const { t } = usePrefs();
  const { signedIn } = useSession();
  const router = useRouter();
  const [failed, setFailed] = useState(false);
  const once = useRef(false);
  useEffect(() => {
    if (once.current) return;
    once.current = true;
    const code = window.location.hash.slice(1);
    window.history.replaceState(null, "", "/open");
    if (!code) return setFailed(true);
    api.localSession(code).then(async (me) => {
      signedIn(me);
      const { first } = await api.local().catch(() => ({ first: false }));
      router.replace(first ? "/local" : "/");
    }, () => setFailed(true));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return failed ? <SignedOut /> : <p className="muted" role="status">{t("loc.opening")}</p>;
}
