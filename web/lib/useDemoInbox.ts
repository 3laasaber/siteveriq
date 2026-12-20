"use client";

import { useEffect, useState } from "react";
import { api } from "./api";

/** True on preview deployments, where emails are kept in the demo inbox instead of being sent. */
export function useDemoInbox(): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => {
    api.health().then((h) => setOn(!!h.demo_inbox), () => setOn(false));
  }, []);
  return on;
}
