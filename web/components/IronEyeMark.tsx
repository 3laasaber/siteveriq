/**
 * IronEye mark: a shield outline holding an open eye. The iris ring is the product's evidence lens and the
 * amber pupil the point it is focused on. Drawn for this product; no third-party artwork.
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
      <path
        className="ie-shield"
        d="M32 4.5 53.5 12v17.5c0 14-9.2 24.2-21.5 30-12.3-5.8-21.5-16-21.5-30V12Z"
        stroke="currentColor"
        strokeWidth="4"
        strokeLinejoin="round"
      />
      <path
        className="ie-lid"
        d="M15 32.5c4.6-7.6 10.4-11.4 17-11.4s12.4 3.8 17 11.4c-4.6 7.6-10.4 11.4-17 11.4S19.6 40.1 15 32.5Z"
        stroke="currentColor"
        strokeWidth="3.2"
        strokeLinejoin="round"
      />
      <circle className="ie-iris" cx="32" cy="32.5" r="6.6" stroke="currentColor" strokeWidth="3" />
      <circle className="ie-pupil" cx="32" cy="32.5" r="2.9" fill="var(--iris, #f5a524)" />
    </svg>
  );
}
