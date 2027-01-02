import type { ReactNode } from "react";

/** Small stroke icon set (24px grid). Decorative unless a label is given. */
const PATHS: Record<string, ReactNode> = {
  overview: <path d="M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-4H4zM14 4v4h6V4z" />,
  runs: <path d="M4 6h16M4 12h10M4 18h7M17 15l3 3-3 3" />,
  newRun: <path d="M12 5v14M5 12h14" />,
  search: <path d="M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4" />,
  moon: <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />,
  language: <path d="M4 5h9M8.5 3v2M6 5c.5 3 2.5 5.5 5 7M11 5c-.6 3.4-3 6.3-6 8M13 21l4-9 4 9M14.5 18h5" />,
  home: <path d="M4 11 12 4l8 7M6 9.5V20h12V9.5" />,
  settings: (
    <path d="M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM4 12h2M18 12h2M12 4v2M12 18v2M6.3 6.3l1.4 1.4M16.3 16.3l1.4 1.4M6.3 17.7l1.4-1.4M16.3 7.7l1.4-1.4" />
  ),
  play: <path d="M8 5.5v13l10.5-6.5z" />,
  pause: <path d="M8 5v14M16 5v14" strokeWidth={3} />,
  steps: <path d="M5 18h4v-4h4v-4h4V6h2" />,
  clock: <path d="M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z" />,
  coin: <path d="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM14.5 9.2c-.5-.8-1.4-1.2-2.5-1.2-1.4 0-2.5.8-2.5 2s1.1 1.7 2.5 2 2.5.8 2.5 2-1.1 2-2.5 2c-1.1 0-2-.4-2.5-1.2M12 6.5V8M12 16v1.5" />,
  sparkle: <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.7 2.3L22 19l-2.3.7L19 22l-.7-2.3L16 19l2.3-.7z" />,
  card: <path d="M3 7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 10h18M7 15h3" />,
  local: <path d="M4 5h16v11H4zM9 20h6M12 16v4M9 10.5l2 2 4-4" />,
  monitor: <path d="M4 5h16v11H4zM9 20h6M12 16v4" />,
  shield: <path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z" />,
  link: <path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" />,
  arrow: <path d="M5 12h14M13 6l6 6-6 6" />,
  signOut: <path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10" />,
  domains: <path d="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3.5 9h17M3.5 15h17M12 3c2.5 2.4 3.6 5.4 3.6 9s-1.1 6.6-3.6 9c-2.5-2.4-3.6-5.4-3.6-9S9.5 5.4 12 3z" />,
  billing: <path d="M3 7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 10h18M7 15h3" />,
  team: <path d="M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c.6-3.4 3.3-5.5 6.5-5.5s5.9 2.1 6.5 5.5M16 4.3a3.5 3.5 0 0 1 0 6.4M18 14.8c1.8.7 3.1 2.6 3.5 5.2" />,
  monitoring: <path d="M3 12h4l2.5-6 4 12 2.5-6H21" />,
  more: <path d="M5 12h.01M12 12h.01M19 12h.01" strokeWidth={3} />,
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  close: <path d="M6 6l12 12M18 6L6 18" />,
  copy: <path d="M9 9h10v11H9zM5 15V4h10" />,
  chatbot: <path d="M4 5h16v11H11l-5 4v-4H4zM8.5 10.5h.01M12 10.5h.01M15.5 10.5h.01" />,
  dashboard: <path d="M4 19a8.5 8.5 0 1 1 16 0M12 15l4-5M12 15h.01" />,
  schedules: <path d="M4 6h16v14H4zM4 10.5h16M8 3.5V7M16 3.5V7M12 13.5v2.5l2 1" />,
  audit: <path d="M6 3h12v18H6zM9 8h6M9 12h6M9 16h3" />,
  assessment: <path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6zM8.5 12l2.5 2.5 4.5-5" />,
  load: <path d="M4 20V13M9 20V9M14 20v-8M19 20V4" />,
  demo: <path d="M4 5h16v11H4zM9 20h6M12 16v4M10.5 8.5v4l3.5-2z" />,
  alert: <path d="M12 5v9M12 18.5h.01" strokeWidth={2.6} />,
  minus: <path d="M6 12h12" strokeWidth={2.6} />,
  stop: <path d="M7 7h10v10H7z" />,
  pointer: <path d="M6 3.5l12.5 9.3-6 .9-3 5.8z" />,
  release: <path d="M9 14l-5-5 5-5M4 9h9a6 6 0 0 1 0 12h-2" />,
  expand: <path d="M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7" />,
  shrink: <path d="M20 10h-6V4M14 10l6-6M4 14h6v6M10 14l-6 6" />,
  zoomIn: <path d="M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5L20 20M8 10.5h5M10.5 8v5" />,
  zoomOut: <path d="M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5L20 20M8 10.5h5" />,
  up: <path d="M12 19V5M6 11l6-6 6 6" />,
  down: <path d="M12 5v14M6 13l6 6 6-6" />,
  report: <path d="M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6" />,
};

export function Icon({ name, size = 20, label }: { name: keyof typeof PATHS | string; size?: number; label?: string }) {
  return (
    <svg
      className="icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
    >
      {PATHS[name]}
    </svg>
  );
}
