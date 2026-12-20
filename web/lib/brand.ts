// Customer-facing product name. Repository, package, API paths, storage keys and verification records keep
// their SiteVeriq identifiers for compatibility (see backend/siteveriq/brand.py). Trademark and domain
// clearance is pending, so the name can be changed in one place at build time.
export const BRAND = process.env.NEXT_PUBLIC_BRAND_NAME?.trim() || "IronEye";
