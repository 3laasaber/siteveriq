"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiError, api, type RunDetail } from "@/lib/api";
import { useLocal } from "@/lib/local";
import { usePrefs } from "@/lib/prefs";
import { useSession } from "@/lib/session";

/** A copy that names nobody, and the way to delete a scan for good. */
export function Keep({ run }: { run: RunDetail }) {
  const { t } = usePrefs();
  const { me } = useSession();
  const router = useRouter();
  const local = useLocal();
  const [sure, setSure] = useState(false);
  const [error, setError] = useState("");
  if (!me || me.org.role === "member") return null;
  async function remove() {
    try {
      await api.deleteRun(run.id);
      router.replace("/runs");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("apiDown"));
    }
  }
  return (
    <section className="keep" data-testid="keep">
      {local && <p className="help">{t("loc.keepIt")}</p>}
      <p className="help">
        <a className="button secondary small" href={`/api/runs/${run.id}/report.json?redact=true`} download data-testid="for-others">{t("loc.forOthers")}</a>
        <span>{t("loc.forOthersText")}</span>
      </p>
      {sure ? (
        <p role="group" aria-label={t("run.delete")}>
          <span>{t("run.deleteSure")}</span>
          <button type="button" className="button danger small" onClick={remove} data-testid="delete-yes">{t("run.deleteYes")}</button>
          <button type="button" className="button secondary small" autoFocus onClick={() => setSure(false)}>{t("run.deleteNo")}</button>
        </p>
      ) : (
        <p><button type="button" className="button danger small" onClick={() => setSure(true)} data-testid="delete-run">{t("run.delete")}</button></p>
      )}
      {error && <p className="alert" role="alert">{error}</p>}
    </section>
  );
}
