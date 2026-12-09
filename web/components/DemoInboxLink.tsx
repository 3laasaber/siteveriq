"use client";

import Link from "next/link";
import { usePrefs } from "@/lib/prefs";
import { useDemoInbox } from "@/lib/useDemoInbox";

export function DemoInboxLink({ to }: { to?: string }) {
  const { t } = usePrefs();
  const on = useDemoInbox();
  if (!on) return null;
  return (
    <Link href={to ? `/inbox?to=${encodeURIComponent(to)}` : "/inbox"} className="text-link" data-testid="demo-inbox-link">
      {t("inbox.link")}
    </Link>
  );
}
