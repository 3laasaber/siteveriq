import { useId } from "react";

/**
 * IronEye mark: a forged shield holding an open eye whose iris is a scanning aperture.
 * Original artwork (no third-party assets). Decorative by default; pass `title` to make it an image.
 */
export function BrandMark({ size = 32, title, className }: { size?: number; title?: string; className?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg
      className={`brand-svg${className ? ` ${className}` : ""}`}
      width={size}
      height={size}
      viewBox="0 0 32 32"
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      focusable="false"
    >
      <defs>
        <linearGradient id={`${id}-steel`} x1="6" y1="3" x2="26" y2="30" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#2a3546" />
          <stop offset="0.55" stopColor="#121a27" />
          <stop offset="1" stopColor="#070b12" />
        </linearGradient>
        <radialGradient id={`${id}-iris`} cx="16" cy="16" r="4.6" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#cff8ff" />
          <stop offset="0.45" stopColor="#38d9ef" />
          <stop offset="1" stopColor="#0a8aa3" />
        </radialGradient>
      </defs>
      {/* shield */}
      <path
        d="M16 2.2 27.4 6.4V15c0 7-4.8 12.3-11.4 14.8C9.4 27.3 4.6 22 4.6 15V6.4z"
        fill={`url(#${id}-steel)`}
        stroke="rgba(255,255,255,0.22)"
        strokeWidth="0.8"
      />
      {/* forged bevel along the top edge */}
      <path d="M6.2 7.5 16 3.9l9.8 3.6" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="0.7" strokeLinecap="round" />
      {/* eye */}
      <path d="M8 16.2c2.5-4.3 5-5.7 8-5.7s5.5 1.4 8 5.7c-2.5 4.2-5 5.6-8 5.6s-5.5-1.4-8-5.6z" fill="#eef7f8" />
      {/* iris: an aperture with six blades */}
      <circle cx="16" cy="16.1" r="4.3" fill={`url(#${id}-iris)`} />
      <g stroke="#0b6a66" strokeWidth="0.55" strokeLinecap="round" opacity="0.85">
        <path d="M16 12.4v2M19.2 14.2l-1.7 1M19.2 18l-1.7-1M16 19.8v-2M12.8 18l1.7-1M12.8 14.2l1.7 1" />
      </g>
      {/* pupil: a rounded square, a screen seen by the eye */}
      <rect x="14.6" y="14.7" width="2.8" height="2.8" rx="0.8" fill="#071017" />
      <circle cx="17.7" cy="14.2" r="0.75" fill="#ffffff" />
    </svg>
  );
}

/** Mark + word. The word stays Latin in Arabic: "IronEye" is the product name. */
export function BrandLockup({ size = 30, className }: { size?: number; className?: string }) {
  return (
    <span className={`brand-lockup${className ? ` ${className}` : ""}`}>
      <BrandMark size={size} />
      <span className="brand-word" dir="ltr" lang="en">
        Iron<span>Eye</span>
      </span>
    </span>
  );
}
