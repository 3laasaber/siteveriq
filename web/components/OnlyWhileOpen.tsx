"use client";

import { Icon } from "./Icon";
import { useLocal } from "@/lib/local";
import { usePrefs } from "@/lib/prefs";

/** On the customer's own computer nothing looks at a website while the program is closed. The pages that promise a watch say so. */
export function OnlyWhileOpen() {
  const { t } = usePrefs();
  return useLocal() ? <p className="notice" data-testid="only-while-open"><Icon name="local" size={18} /> <span>{t("loc.onlyWhileOpen")}</span></p> : null;
}
