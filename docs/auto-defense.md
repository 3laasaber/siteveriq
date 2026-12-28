# Auto defense

Applies a protection the customer approved through Cloudflare's official API, checks it from outside and can take it back.
Code: `backend/siteveriq/edge.py`, screen: `web/components/AutoDefense.tsx` (page of a monitored domain).

| Step | What happens |
| --- | --- |
| Connect | An owner or admin enters an API token limited to the zone. It stays in the API process's memory for 8 hours. It is never stored, logged or returned. |
| Choose and approve | The exact header or setting is shown. Nothing is sent without the approval tick. |
| Before | The proof of ownership is read again. The site must answer. A header the site already sends is never replaced. |
| Apply | Cloudflare validates the rule first (`dry_run`), then one rule of our own is added. Rules of the customer are never edited. |
| After | The site is read from outside. When it answers with another status, or the header cannot be seen within 20 seconds, the change is taken back at once and reported as taken back. |
| Take back | Deletes our rule, or restores the setting's old value. A setting someone else changed since then is left alone. |

Token permissions: Zone: Read, Transform Rules: Edit; Zone Settings: Edit only for "always HTTPS" and attack mode. These two
cover the whole zone, so they are offered only when the proven hostname is the zone itself.

## What was tested, and what was not

- `tests/test_edge.py` and `web/e2e/defense.spec.ts` run against `labs/edge.py`, a local stand-in that serves these API calls
  and passes real visitors on to the demo shop with the rules applied. The request bodies were also validated against
  Cloudflare's published OpenAPI description.
- **It has not been run against the real Cloudflare yet.** That needs a zone and a token from the owner.
- After an API restart the token must be entered again before a change can be taken back. The rule can always be deleted in
  Cloudflare too; its description starts with the product name.
