"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { ApiError, ApiUnreachable, api, type Me } from "./api";
import { sanitize, usePrefs, type PrefsState } from "./prefs";

/** The saved form of preferences: the same keys in the same order, so equal choices compare equal. */
function serialize(p: PrefsState): string {
  const { lang, palette, appearance, accentLight, accentDark, motion } = p;
  return JSON.stringify({ lang, palette, appearance, accentLight, accentDark, motion });
}

/** "unavailable": the API is not deployed behind this web app (the host answered, not the API). "error": the
 * request failed (network down, or cancelled because the page is navigating away). */
export type SessionStatus = "loading" | "anon" | "authed" | "error" | "unavailable";

type Session = {
  status: SessionStatus;
  me: Me | null;
  /** Call after a successful sign-in or sign-up response. */
  signedIn: (me: Me) => void;
  signOut: () => Promise<void>;
  refresh: () => Promise<void>;
};

const SessionContext = createContext<Session | null>(null);

const PENDING_KEY = "sv-prefs-pending";
function markPending() {
  try {
    localStorage.setItem(PENDING_KEY, "1");
  } catch {
    /* storage unavailable: the server copy wins on the next load */
  }
}
function clearPending() {
  try {
    localStorage.removeItem(PENDING_KEY);
  } catch {
    /* ignore */
  }
}
function hasPending(): boolean {
  try {
    return localStorage.getItem(PENDING_KEY) === "1";
  } catch {
    return false;
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const prefs = usePrefs();
  const [status, setStatus] = useState<SessionStatus>("loading");
  const [me, setMe] = useState<Me | null>(null);
  // Server preferences win when a session starts; afterwards local changes are saved back.
  const synced = useRef<string | null>(null);
  const prefsRef = useRef(prefs);
  prefsRef.current = prefs;

  /**
   * Adopt a session. On an explicit sign-in the account's preferences win. On a page load, a change made on
   * this device that had not reached the server yet (e.g. a reload within the save debounce) wins instead, and
   * is sent up, so a fresh choice is never reverted by an older server copy.
   */
  const adopt = useCallback(
    (m: Me, explicit = true) => {
      setMe(m);
      setStatus("authed");
      if (explicit) clearPending();
      if (!explicit && hasPending()) {
        synced.current = "";
      } else if (m.prefs) {
        prefs.set(m.prefs);
        // Compare in the saved form: a partial or differently ordered server copy is not a local change to send back
        // (sending it would overwrite a newer choice made on another device).
        synced.current = serialize(sanitize({ ...prefsRef.current, ...m.prefs }));
      } else {
        synced.current = "";
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );
  // A question about the session that was asked before signing in must not sign the person out with its old answer.
  const turn = useRef(0);
  const signedIn = useCallback((m: Me) => {
    turn.current++;
    adopt(m, true);
  }, [adopt]);

  const refresh = useCallback(async () => {
    const mine = ++turn.current;
    try {
      const { me: m } = await api.session();
      if (mine !== turn.current) return;
      if (m) {
        adopt(m, false);
      } else {
        setMe(null);
        setStatus("anon");
      }
    } catch (err) {
      if (mine !== turn.current) return;
      setMe(null);
      setStatus(err instanceof ApiError && err.status === 401 ? "anon" : err instanceof ApiUnreachable ? "unavailable" : "error");
    }
  }, [adopt]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Save preference changes for signed-in users (debounced; skips echoes of what the server sent).
  const current = serialize(prefs);
  // The newest local value: a save that finishes after a newer change must not mark that change as saved.
  const latest = useRef(current);
  latest.current = current;
  useEffect(() => {
    if (status !== "authed" || synced.current === null || synced.current === current) return;
    markPending();
    const timer = setTimeout(() => {
      api
        .savePrefs(JSON.parse(current))
        .then(() => {
          synced.current = current;
          if (latest.current === current) clearPending();
        })
        .catch(() => {
          /* stays saved on this device; retried on the next change */
        });
    }, 400);
    return () => clearTimeout(timer);
  }, [current, status]);

  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      turn.current++;
      synced.current = null;
      clearPending();
      setMe(null);
      setStatus("anon");
    }
  }, []);

  return (
    <SessionContext.Provider value={{ status, me, signedIn, signOut, refresh }}>{children}</SessionContext.Provider>
  );
}

export function useSession(): Session {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession outside SessionProvider");
  return ctx;
}
