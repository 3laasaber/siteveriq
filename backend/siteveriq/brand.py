"""Customer-facing product name.

The product is presented as IronEye. The Python package, repository, database, environment variable prefix,
API paths, webhook header (`SiteVeriq-Signature`), domain-verification record and file
(`siteveriq-verify=`, `/.well-known/siteveriq-verify.txt`) and probe User-Agents keep their names, so existing
data, integrations, published proofs and customers' allow-lists keep working. Trademark and domain clearance
for the name is pending, so it can be changed in one place (`SITEVERIQ_BRAND_NAME`).
"""

import os

BRAND = os.environ.get("SITEVERIQ_BRAND_NAME", "").strip() or "IronEye"
SYSTEM_ACTOR = "system"  # stored for automatic recommendation events; shown as the product name


def actor_display(name: str | None, user_id: str | None) -> str | None:
    """Automatic events (no user) were stored as "SiteVeriq" before the rename, and as "system" since."""
    if user_id is None and name in ("SiteVeriq", SYSTEM_ACTOR):
        return BRAND
    return name
