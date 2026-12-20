/**
 * IronEye mark: an owl's tufts over a single wide-open eye. Drawn for this product; no third-party artwork.
 * Decorative by default; pass `title` to make it an image with a name.
 */
export function IronEyeMark({ size = 28, title, className = "" }: { size?: number; title?: string; className?: string }) {
  return (
    <svg
      className={`ie-mark ${className}`}
      width={size}
      height={size}
      viewBox="0 0 64 64"
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
      fill="none"
    >
      {/* Two tufts and one wide-open eye. */}
      <path d="M9 26 7 6l17 8M55 26l2-20-17 8" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="32" cy="36" r="24" fill="currentColor" />
      <circle className="ie-iris" cx="32" cy="36" r="16.5" fill="var(--iris, #ffb01f)" />
      <circle className="ie-pupil" cx="32" cy="36" r="9.5" fill="#261107" />
      <circle cx="28.5" cy="32" r="3.2" fill="#fff" />
    </svg>
  );
}
