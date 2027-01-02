"use client";

import { useEffect, useState } from "react";
import { api } from "./api";

let known: Promise<boolean> | null = null;

/** Whether this is the edition on the customer's own computer. Undefined until the program has said so. Asked once. */
export function useLocal(): boolean | undefined {
  const [local, setLocal] = useState<boolean>();
  useEffect(() => {
    known ??= api.health().then((h) => !!h.local);
    known.then(setLocal, () => {
      known = null;
      setLocal(false);
    });
  }, []);
  return local;
}
