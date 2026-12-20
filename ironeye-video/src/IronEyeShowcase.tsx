import {
  AbsoluteFill,
  Sequence,
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  Easing,
} from "remotion";

const DARK = "#0a0e1a";
const DARK2 = "#111827";
const DARK3 = "#1e293b";
const ACCENT = "#00e5ff";
const ACCENT2 = "#7c4dff";
const GREEN = "#00e676";
const RED = "#ff1744";
const ORANGE = "#ff9100";
const YELLOW = "#ffd740";
const WHITE = "#ffffff";
const MUTED = "#8892b0";
const BORDER = "#1e2d3d";

const FONT = "Inter, system-ui, sans-serif";

function GlowOrb({ x, y, size, color, opacity }: { x: number; y: number; size: number; color: string; opacity: number }) {
  return (
    <div style={{ position: "absolute", left: x, top: y, width: size, height: size, borderRadius: "50%", background: `radial-gradient(circle, ${color}25 0%, transparent 70%)`, opacity }} />
  );
}

function GridBg({ opacity }: { opacity: number }) {
  return (
    <div style={{ position: "absolute", inset: 0, opacity, backgroundImage: `linear-gradient(${ACCENT}06 1px, transparent 1px), linear-gradient(90deg, ${ACCENT}06 1px, transparent 1px)`, backgroundSize: "60px 60px" }} />
  );
}

function Sidebar({ activeIndex }: { activeIndex: number }) {
  const items = [
    { icon: "📊", label: "Dashboard" },
    { icon: "🔍", label: "Scan" },
    { icon: "🛡️", label: "Defense" },
    { icon: "📋", label: "Reports" },
    { icon: "⏰", label: "Schedules" },
    { icon: "📝", label: "Audit Log" },
    { icon: "⚙️", label: "Settings" },
  ];
  return (
    <div style={{ width: 220, background: DARK2, borderRight: `1px solid ${BORDER}`, padding: "24px 0", display: "flex", flexDirection: "column", gap: 4 }}>
      <div style={{ padding: "0 20px 24px", display: "flex", alignItems: "center", gap: 10 }}>
        <span style={{ fontSize: 28 }}>🦉</span>
        <span style={{ fontFamily: FONT, fontSize: 22, fontWeight: 800, color: WHITE }}>Iron<span style={{ color: ACCENT }}>Eye</span></span>
      </div>
      {items.map((item, i) => (
        <div key={i} style={{ padding: "10px 20px", display: "flex", alignItems: "center", gap: 10, background: i === activeIndex ? `${ACCENT}15` : "transparent", borderLeft: i === activeIndex ? `3px solid ${ACCENT}` : "3px solid transparent" }}>
          <span style={{ fontSize: 16 }}>{item.icon}</span>
          <span style={{ fontFamily: FONT, fontSize: 14, color: i === activeIndex ? ACCENT : MUTED }}>{item.label}</span>
        </div>
      ))}
    </div>
  );
}

function TopBar({ title, lang }: { title: string; lang: "EN" | "AR" }) {
  return (
    <div style={{ height: 60, background: DARK2, borderBottom: `1px solid ${BORDER}`, display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 30px" }}>
      <span style={{ fontFamily: FONT, fontSize: 18, fontWeight: 600, color: WHITE }}>{title}</span>
      <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
        <div style={{ padding: "4px 12px", borderRadius: 6, background: `${ACCENT}20`, border: `1px solid ${ACCENT}40` }}>
          <span style={{ fontFamily: FONT, fontSize: 12, fontWeight: 600, color: ACCENT }}>{lang}</span>
        </div>
        <div style={{ width: 32, height: 32, borderRadius: "50%", background: `linear-gradient(135deg, ${ACCENT}, ${ACCENT2})`, display: "flex", alignItems: "center", justifyContent: "center" }}>
          <span style={{ fontFamily: FONT, fontSize: 14, fontWeight: 700, color: DARK }}>A</span>
        </div>
      </div>
    </div>
  );
}

function ScoreCircle({ score, label, color, size }: { score: number; label: string; color: string; size: number }) {
  const r = size / 2 - 6;
  const circ = 2 * Math.PI * r;
  const filled = circ * (score / 100);
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 8 }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={`${color}20`} strokeWidth={5} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={5} strokeDasharray={`${filled} ${circ - filled}`} strokeDashoffset={circ / 4} strokeLinecap="round" />
        <text x={size / 2} y={size / 2 + 1} textAnchor="middle" dominantBaseline="middle" fill={color} fontFamily={FONT} fontSize={size * 0.28} fontWeight="800">{score}</text>
      </svg>
      <span style={{ fontFamily: FONT, fontSize: 12, color: MUTED, textTransform: "uppercase", letterSpacing: 1 }}>{label}</span>
    </div>
  );
}

// Scene 1: Intro (0-3s)
function IntroScene() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const owlScale = interpolate(frame, [0, 1.2 * fps], [0.3, 1], { extrapolateRight: "clamp", easing: Easing.spring({ damping: 100 }) });
  const owlOp = interpolate(frame, [0, 0.8 * fps], [0, 1], { extrapolateRight: "clamp" });
  const titleOp = interpolate(frame, [0.6 * fps, 1.4 * fps], [0, 1], { extrapolateRight: "clamp" });
  const subOp = interpolate(frame, [1 * fps, 1.8 * fps], [0, 1], { extrapolateRight: "clamp" });
  const lineW = interpolate(frame, [1.4 * fps, 2.2 * fps], [0, 500], { extrapolateRight: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) });

  return (
    <AbsoluteFill style={{ background: DARK, justifyContent: "center", alignItems: "center" }}>
      <GridBg opacity={0.5} />
      <GlowOrb x={300} y={150} size={500} color={ACCENT} opacity={0.3} />
      <GlowOrb x={1200} y={500} size={400} color={ACCENT2} opacity={0.2} />
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16, zIndex: 1 }}>
        <div style={{ scale: String(owlScale), opacity: owlOp, fontSize: 120, lineHeight: 1, filter: `drop-shadow(0 0 40px ${ACCENT}40)` }}>🦉</div>
        <h1 style={{ fontFamily: FONT, fontSize: 96, fontWeight: 800, color: WHITE, opacity: titleOp, letterSpacing: "-3px", margin: 0 }}>
          Iron<span style={{ color: ACCENT }}>Eye</span>
        </h1>
        <div style={{ width: lineW, height: 3, background: `linear-gradient(90deg, transparent, ${ACCENT}, transparent)` }} />
        <p style={{ fontFamily: FONT, fontSize: 26, color: MUTED, opacity: subOp, margin: 0, letterSpacing: "5px", textTransform: "uppercase" }}>
          AI-Powered Cybersecurity Intelligence
        </p>
      </div>
    </AbsoluteFill>
  );
}

// Scene 2: Dashboard Overview (3-8s)
function DashboardScene() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const panelOp = interpolate(frame, [0, 0.5 * fps], [0, 1], { extrapolateRight: "clamp" });
  const scoreProgress = interpolate(frame, [0.3 * fps, 1.5 * fps], [0, 1], { extrapolateRight: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) });

  const recentScans = [
    { domain: "example.com", score: 87, status: "Complete", time: "2 min ago" },
    { domain: "mysite.org", score: 62, status: "Complete", time: "1 hour ago" },
    { domain: "shop.test", score: 94, status: "Complete", time: "3 hours ago" },
  ];

  return (
    <AbsoluteFill style={{ background: DARK, display: "flex" }}>
      <Sidebar activeIndex={0} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
        <TopBar title="Dashboard" lang="EN" />
        <div style={{ flex: 1, padding: 30, opacity: panelOp }}>
          <div style={{ display: "flex", gap: 24, marginBottom: 30 }}>
            <ScoreCircle score={Math.round(82 * scoreProgress)} label="Overall" color={ACCENT} size={110} />
            <ScoreCircle score={Math.round(78 * scoreProgress)} label="Security" color={GREEN} size={110} />
            <ScoreCircle score={Math.round(91 * scoreProgress)} label="Performance" color={ACCENT2} size={110} />
            <ScoreCircle score={Math.round(85 * scoreProgress)} label="Functional" color={ORANGE} size={110} />
            <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 12 }}>
              {[{ label: "Critical", count: 2, color: RED }, { label: "High", count: 5, color: ORANGE }, { label: "Medium", count: 12, color: YELLOW }, { label: "Low", count: 8, color: GREEN }].map((s, i) => {
                const barW = interpolate(frame, [0.5 * fps + i * 0.15 * fps, 1.2 * fps + i * 0.15 * fps], [0, 100], { extrapolateRight: "clamp", extrapolateLeft: "clamp" });
                return (
                  <div key={i} style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <span style={{ fontFamily: FONT, fontSize: 12, color: MUTED, width: 60 }}>{s.label}</span>
                    <div style={{ flex: 1, height: 8, background: `${WHITE}08`, borderRadius: 4, overflow: "hidden" }}>
                      <div style={{ width: `${barW}%`, height: "100%", background: s.color, borderRadius: 4 }} />
                    </div>
                    <span style={{ fontFamily: FONT, fontSize: 13, fontWeight: 600, color: s.color, width: 24, textAlign: "right" }}>{s.count}</span>
                  </div>
                );
              })}
            </div>
          </div>
          <div style={{ background: DARK2, borderRadius: 12, border: `1px solid ${BORDER}`, overflow: "hidden" }}>
            <div style={{ padding: "14px 20px", borderBottom: `1px solid ${BORDER}` }}>
              <span style={{ fontFamily: FONT, fontSize: 15, fontWeight: 600, color: WHITE }}>Recent Scans</span>
            </div>
            {recentScans.map((scan, i) => {
              const rowOp = interpolate(frame, [1 * fps + i * 0.2 * fps, 1.4 * fps + i * 0.2 * fps], [0, 1], { extrapolateRight: "clamp", extrapolateLeft: "clamp" });
              return (
                <div key={i} style={{ padding: "12px 20px", display: "flex", alignItems: "center", justifyContent: "space-between", borderBottom: i < 2 ? `1px solid ${BORDER}` : "none", opacity: rowOp }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                    <div style={{ width: 8, height: 8, borderRadius: "50%", background: scan.score >= 80 ? GREEN : ORANGE }} />
                    <span style={{ fontFamily: FONT, fontSize: 14, color: WHITE }}>{scan.domain}</span>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
                    <span style={{ fontFamily: FONT, fontSize: 14, fontWeight: 700, color: scan.score >= 80 ? GREEN : ORANGE }}>{scan.score}/100</span>
                    <span style={{ fontFamily: FONT, fontSize: 12, color: MUTED }}>{scan.time}</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
}

// Scene 3: URL Input + Scan Start (8-13s)
function ScanInputScene() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const url = "https://example.com";
  const typedChars = Math.min(Math.floor(interpolate(frame, [0.5 * fps, 2 * fps], [0, url.length], { extrapolateRight: "clamp", extrapolateLeft: "clamp" })), url.length);
  const typedUrl = url.slice(0, typedChars);
  const cursorVisible = frame % fps < fps / 2;
  const btnOp = interpolate(frame, [2.2 * fps, 2.8 * fps], [0.5, 1], { extrapolateRight: "clamp", extrapolateLeft: "clamp" });
  const btnClicked = frame > 3 * fps;
  const scanStartOp = interpolate(frame, [3 * fps, 3.5 * fps], [0, 1], { extrapolateRight: "clamp", extrapolateLeft: "clamp" });

  return (
    <AbsoluteFill style={{ background: DARK, display: "flex" }}>
      <Sidebar activeIndex={1} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
        <TopBar title="New Scan" lang="EN" />
        <div style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: 60 }}>
          <div style={{ fontSize: 64, marginBottom: 24 }}>🦉</div>
          <h2 style={{ fontFamily: FONT, fontSize: 32, fontWeight: 700, color: WHITE, margin: "0 0 8px" }}>Enter your website URL</h2>
          <p style={{ fontFamily: FONT, fontSize: 16, color: MUTED, margin: "0 0 40px" }}>We'll analyze security, performance, and functionality</p>
          <div style={{ display: "flex", gap: 12, width: 600 }}>
            <div style={{ flex: 1, background: DARK2, border: `2px solid ${typedChars > 0 ? ACCENT : BORDER}`, borderRadius: 12, padding: "14px 20px", display: "flex", alignItems: "center" }}>
              <span style={{ fontFamily: FONT, fontSize: 16, color: typedChars > 0 ? WHITE : MUTED }}>
                {typedChars > 0 ? typedUrl : "https://"}
                {cursorVisible && typedChars < url.length && <span style={{ color: ACCENT }}>|</span>}
              </span>
            </div>
            <div style={{
              background: btnClicked ? `linear-gradient(135deg, ${GREEN}, ${ACCENT})` : `linear-gradient(135deg, ${ACCENT}, ${ACCENT2})`,
              borderRadius: 12, padding: "14px 28px", display: "flex", alignItems: "center", gap: 8, opacity: btnOp,
              scale: btnClicked ? "0.95" : "1",
            }}>
              <span style={{ fontFamily: FONT, fontSize: 16, fontWeight: 700, color: DARK }}>
                {btnClicked ? "Scanning..." : "Start Scan"}
              </span>
            </div>
          </div>
          {btnClicked && (
            <div style={{ marginTop: 40, display: "flex", alignItems: "center", gap: 12, opacity: scanStartOp }}>
              <div style={{ width: 20, height: 20, borderRadius: "50%", border: `3px solid ${ACCENT}`, borderTopColor: "transparent" }} />
              <span style={{ fontFamily: FONT, fontSize: 15, color: ACCENT }}>Initializing 7 security engines...</span>
            </div>
          )}
        </div>
      </div>
    </AbsoluteFill>
  );
}

// Scene 4: Scan Progress (13-19s)
function ScanProgressScene() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const engines = [
    { name: "Security Intelligence", icon: "🔍" },
    { name: "Authorized Assessment", icon: "🛡️" },
    { name: "Functional Testing", icon: "⚡" },
    { name: "Performance Analysis", icon: "📊" },
    { name: "Continuous Monitoring", icon: "👁️" },
    { name: "Auto Defense", icon: "🔒" },
    { name: "AI Analysis", icon: "🤖" },
  ];

  const overallProgress = interpolate(frame, [0, 5 * fps], [0, 100], { extrapolateRight: "clamp" });
  const findingsCount = Math.floor(interpolate(frame, [1 * fps, 4.5 * fps], [0, 27], { extrapolateRight: "clamp" }));

  return (
    <AbsoluteFill style={{ background: DARK, display: "flex" }}>
      <Sidebar activeIndex={1} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
        <TopBar title="Scanning: example.com" lang="EN" />
        <div style={{ flex: 1, padding: 30 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 30 }}>
            <div style={{ flex: 1 }}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
                <span style={{ fontFamily: FONT, fontSize: 14, color: MUTED }}>Overall Progress</span>
                <span style={{ fontFamily: FONT, fontSize: 14, fontWeight: 700, color: ACCENT }}>{Math.round(overallProgress)}%</span>
              </div>
              <div style={{ height: 8, background: `${WHITE}08`, borderRadius: 4, overflow: "hidden" }}>
                <div style={{ width: `${overallProgress}%`, height: "100%", background: `linear-gradient(90deg, ${ACCENT}, ${ACCENT2})`, borderRadius: 4 }} />
              </div>
            </div>
            <div style={{ background: DARK2, borderRadius: 10, padding: "10px 20px", border: `1px solid ${BORDER}` }}>
              <span style={{ fontFamily: FONT, fontSize: 24, fontWeight: 800, color: ORANGE }}>{findingsCount}</span>
              <span style={{ fontFamily: FONT, fontSize: 12, color: MUTED, marginLeft: 6 }}>findings</span>
            </div>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            {engines.map((eng, i) => {
              const startAt = i * 0.5 * fps;
              const engProgress = interpolate(frame, [startAt, startAt + 3 * fps], [0, 100], { extrapolateRight: "clamp", extrapolateLeft: "clamp" });
              const done = engProgress >= 100;
              return (
                <div key={i} style={{ background: DARK2, borderRadius: 10, padding: "14px 18px", border: `1px solid ${done ? `${GREEN}30` : BORDER}`, display: "flex", alignItems: "center", gap: 12 }}>
                  <span style={{ fontSize: 22 }}>{eng.icon}</span>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                      <span style={{ fontFamily: FONT, fontSize: 13, fontWeight: 500, color: done ? GREEN : WHITE }}>{eng.name}</span>
                      <span style={{ fontFamily: FONT, fontSize: 11, color: done ? GREEN : MUTED }}>{done ? "Complete" : `${Math.round(engProgress)}%`}</span>
                    </div>
                    <div style={{ height: 4, background: `${WHITE}08`, borderRadius: 2, overflow: "hidden" }}>
                      <div style={{ width: `${engProgress}%`, height: "100%", background: done ? GREEN : ACCENT, borderRadius: 2 }} />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
}

// Scene 5: Results (19-25s)
function ResultsScene() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const findings = [
    { severity: "Critical", title: "Missing Content-Security-Policy", engine: "Security Intelligence", color: RED },
    { severity: "Critical", title: "Cookies without Secure flag", engine: "Security Intelligence", color: RED },
    { severity: "High", title: "No Subresource Integrity (SRI)", engine: "Authorized Assessment", color: ORANGE },
    { severity: "High", title: "CORS misconfiguration detected", engine: "Security Intelligence", color: ORANGE },
    { severity: "Medium", title: "Missing X-Frame-Options", engine: "Security Intelligence", color: YELLOW },
    { severity: "Medium", title: "Open redirect risk", engine: "Authorized Assessment", color: YELLOW },
    { severity: "Low", title: "Server version disclosure", engine: "Security Intelligence", color: GREEN },
  ];

  return (
    <AbsoluteFill style={{ background: DARK, display: "flex" }}>
      <Sidebar activeIndex={1} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
        <TopBar title="Results: example.com" lang="EN" />
        <div style={{ flex: 1, padding: 30, display: "flex", gap: 24 }}>
          <div style={{ flex: 1 }}>
            <div style={{ display: "flex", gap: 16, marginBottom: 24 }}>
              <ScoreCircle score={Math.round(interpolate(frame, [0, 1.5 * fps], [0, 78], { extrapolateRight: "clamp" }))} label="Overall" color={ACCENT} size={90} />
              <ScoreCircle score={Math.round(interpolate(frame, [0.2 * fps, 1.5 * fps], [0, 65], { extrapolateRight: "clamp", extrapolateLeft: "clamp" }))} label="Security" color={RED} size={90} />
              <ScoreCircle score={Math.round(interpolate(frame, [0.4 * fps, 1.5 * fps], [0, 92], { extrapolateRight: "clamp", extrapolateLeft: "clamp" }))} label="Performance" color={GREEN} size={90} />
            </div>
            <div style={{ background: DARK2, borderRadius: 12, border: `1px solid ${BORDER}`, overflow: "hidden" }}>
              <div style={{ padding: "12px 18px", borderBottom: `1px solid ${BORDER}`, display: "flex", justifyContent: "space-between" }}>
                <span style={{ fontFamily: FONT, fontSize: 14, fontWeight: 600, color: WHITE }}>Findings</span>
                <span style={{ fontFamily: FONT, fontSize: 12, color: MUTED }}>27 total</span>
              </div>
              {findings.map((f, i) => {
                const rowOp = interpolate(frame, [0.8 * fps + i * 0.15 * fps, 1.2 * fps + i * 0.15 * fps], [0, 1], { extrapolateRight: "clamp", extrapolateLeft: "clamp" });
                return (
                  <div key={i} style={{ padding: "10px 18px", display: "flex", alignItems: "center", gap: 12, borderBottom: i < findings.length - 1 ? `1px solid ${BORDER}` : "none", opacity: rowOp }}>
                    <div style={{ padding: "2px 8px", borderRadius: 4, background: `${f.color}20`, border: `1px solid ${f.color}40` }}>
                      <span style={{ fontFamily: FONT, fontSize: 10, fontWeight: 700, color: f.color }}>{f.severity}</span>
                    </div>
                    <span style={{ fontFamily: FONT, fontSize: 13, color: WHITE, flex: 1 }}>{f.title}</span>
                    <span style={{ fontFamily: FONT, fontSize: 11, color: MUTED }}>{f.engine}</span>
                  </div>
                );
              })}
            </div>
          </div>
          <div style={{ width: 280 }}>
            <div style={{ background: DARK2, borderRadius: 12, border: `1px solid ${BORDER}`, padding: 18 }}>
              <span style={{ fontFamily: FONT, fontSize: 14, fontWeight: 600, color: WHITE, display: "block", marginBottom: 16 }}>AI Correlations</span>
              {[
                { text: "Headers + Cookies = Session vulnerability chain", conf: 92 },
                { text: "Missing CSP + SRI = Supply chain risk", conf: 88 },
              ].map((c, i) => {
                const cOp = interpolate(frame, [2 * fps + i * 0.4 * fps, 2.8 * fps + i * 0.4 * fps], [0, 1], { extrapolateRight: "clamp", extrapolateLeft: "clamp" });
                return (
                  <div key={i} style={{ marginBottom: 14, opacity: cOp }}>
                    <p style={{ fontFamily: FONT, fontSize: 12, color: MUTED, margin: "0 0 4px", lineHeight: 1.4 }}>{c.text}</p>
                    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      <div style={{ flex: 1, height: 4, background: `${WHITE}08`, borderRadius: 2, overflow: "hidden" }}>
                        <div style={{ width: `${c.conf}%`, height: "100%", background: ACCENT2, borderRadius: 2 }} />
                      </div>
                      <span style={{ fontFamily: FONT, fontSize: 11, fontWeight: 600, color: ACCENT2 }}>{c.conf}%</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
}

// Scene 6: Defense Recommendations (25-30s)
function DefenseScene() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const codeSnippet = `Content-Security-Policy:
  default-src 'self';
  script-src 'self' 'nonce-{random}';
  style-src 'self' 'unsafe-inline';
  img-src 'self' data: https:;
  connect-src 'self' https://api.*;`;

  const codeLines = codeSnippet.split("\n");
  const visibleLines = Math.min(Math.floor(interpolate(frame, [1 * fps, 2.5 * fps], [0, codeLines.length], { extrapolateRight: "clamp", extrapolateLeft: "clamp" })), codeLines.length);

  return (
    <AbsoluteFill style={{ background: DARK, display: "flex" }}>
      <Sidebar activeIndex={2} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
        <TopBar title="Defense Recommendations" lang="EN" />
        <div style={{ flex: 1, padding: 30, display: "flex", gap: 24 }}>
          <div style={{ flex: 1 }}>
            {[
              { title: "Add Content-Security-Policy", severity: "Critical", status: "Fix Available" },
              { title: "Set Secure + HttpOnly on cookies", severity: "Critical", status: "Fix Available" },
              { title: "Implement Subresource Integrity", severity: "High", status: "Fix Available" },
            ].map((rec, i) => {
              const rOp = interpolate(frame, [0.3 * fps + i * 0.2 * fps, 0.8 * fps + i * 0.2 * fps], [0, 1], { extrapolateRight: "clamp", extrapolateLeft: "clamp" });
              return (
                <div key={i} style={{ background: i === 0 ? `${ACCENT}08` : DARK2, borderRadius: 12, border: `1px solid ${i === 0 ? `${ACCENT}30` : BORDER}`, padding: 18, marginBottom: 12, opacity: rOp }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span style={{ fontFamily: FONT, fontSize: 15, fontWeight: 600, color: WHITE }}>{rec.title}</span>
                    <div style={{ padding: "3px 10px", borderRadius: 20, background: `${GREEN}20` }}>
                      <span style={{ fontFamily: FONT, fontSize: 11, fontWeight: 600, color: GREEN }}>{rec.status}</span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
          <div style={{ width: 460, background: "#0d1117", borderRadius: 12, border: `1px solid ${BORDER}`, overflow: "hidden" }}>
            <div style={{ padding: "10px 16px", background: "#161b22", borderBottom: `1px solid ${BORDER}`, display: "flex", alignItems: "center", gap: 8 }}>
              <div style={{ width: 10, height: 10, borderRadius: "50%", background: RED }} />
              <div style={{ width: 10, height: 10, borderRadius: "50%", background: YELLOW }} />
              <div style={{ width: 10, height: 10, borderRadius: "50%", background: GREEN }} />
              <span style={{ fontFamily: FONT, fontSize: 12, color: MUTED, marginLeft: 8 }}>nginx.conf</span>
            </div>
            <div style={{ padding: "16px 20px" }}>
              {codeLines.slice(0, visibleLines).map((line, i) => (
                <div key={i} style={{ fontFamily: "'Fira Code', 'Courier New', monospace", fontSize: 13, color: i === 0 ? ACCENT : `${WHITE}cc`, lineHeight: 1.8, whiteSpace: "pre" }}>
                  <span style={{ color: `${MUTED}60`, marginRight: 16, userSelect: "none" }}>{i + 1}</span>
                  {line}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
}

// Scene 7: Bilingual Toggle (30-34s)
function BilingualScene() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const switched = frame > 1.5 * fps;
  const switchProgress = interpolate(frame, [1.5 * fps, 2 * fps], [0, 1], { extrapolateRight: "clamp", extrapolateLeft: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) });

  return (
    <AbsoluteFill style={{ background: DARK, display: "flex" }}>
      <Sidebar activeIndex={0} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
        <TopBar title={switched ? "لوحة التحكم" : "Dashboard"} lang={switched ? "AR" : "EN"} />
        <div style={{ flex: 1, padding: 30, direction: switched ? "rtl" : "ltr" }}>
          <div style={{ display: "flex", justifyContent: "center", marginBottom: 30 }}>
            <div style={{ background: DARK2, borderRadius: 50, padding: 4, display: "flex", border: `1px solid ${BORDER}` }}>
              <div style={{ padding: "8px 24px", borderRadius: 50, background: !switched ? ACCENT : "transparent" }}>
                <span style={{ fontFamily: FONT, fontSize: 14, fontWeight: 600, color: !switched ? DARK : MUTED }}>English</span>
              </div>
              <div style={{ padding: "8px 24px", borderRadius: 50, background: switched ? ACCENT : "transparent" }}>
                <span style={{ fontFamily: FONT, fontSize: 14, fontWeight: 600, color: switched ? DARK : MUTED }}>العربية</span>
              </div>
            </div>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, opacity: interpolate(switchProgress, [0, 0.5], [switched ? 0 : 1, 1], { extrapolateRight: "clamp" }) }}>
            {[
              { en: "Total Scans", ar: "إجمالي الفحوصات", value: "142", icon: "🔍" },
              { en: "Active Alerts", ar: "التنبيهات النشطة", value: "8", icon: "🔔" },
              { en: "Security Score", ar: "نقاط الأمان", value: "87/100", icon: "🛡️" },
              { en: "Domains Monitored", ar: "النطاقات المراقبة", value: "12", icon: "🌐" },
            ].map((card, i) => (
              <div key={i} style={{ background: DARK2, borderRadius: 12, border: `1px solid ${BORDER}`, padding: "20px 24px", display: "flex", alignItems: "center", gap: 16 }}>
                <span style={{ fontSize: 32 }}>{card.icon}</span>
                <div>
                  <div style={{ fontFamily: FONT, fontSize: 13, color: MUTED }}>{switched ? card.ar : card.en}</div>
                  <div style={{ fontFamily: FONT, fontSize: 28, fontWeight: 800, color: WHITE }}>{card.value}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
}

// Scene 8: Engines Grid (34-38s)
function EnginesGridScene() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const allEngines = [
    { icon: "🔍", name: "Security Intelligence", desc: "Headers, cookies, CSP analysis", color: RED },
    { icon: "🛡️", name: "Authorized Assessment", desc: "CORS, SRI, redirect scanning", color: ACCENT },
    { icon: "⚡", name: "Functional Testing", desc: "Forms, links, error detection", color: GREEN },
    { icon: "📊", name: "Performance Intelligence", desc: "Load time, resource analysis", color: ORANGE },
    { icon: "👁️", name: "Continuous Monitoring", desc: "24/7 change detection", color: ACCENT2 },
    { icon: "🔒", name: "Auto Defense", desc: "Automated fix recommendations", color: GREEN },
    { icon: "🤖", name: "AI Security Assistant", desc: "Correlation & risk analysis", color: YELLOW },
  ];

  return (
    <AbsoluteFill style={{ background: DARK, justifyContent: "center", alignItems: "center" }}>
      <GridBg opacity={0.3} />
      <GlowOrb x={-100} y={200} size={500} color={ACCENT2} opacity={0.15} />
      <GlowOrb x={1400} y={-50} size={400} color={ACCENT} opacity={0.15} />
      <div style={{ zIndex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 40 }}>
        <h2 style={{ fontFamily: FONT, fontSize: 48, fontWeight: 700, color: WHITE, margin: 0 }}>
          7 Security <span style={{ color: ACCENT }}>Engines</span>
        </h2>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 16, maxWidth: 1200, justifyContent: "center" }}>
          {allEngines.map((eng, i) => {
            const delay = 0.3 * fps + i * 0.12 * fps;
            const o = interpolate(frame, [delay, delay + 0.4 * fps], [0, 1], { extrapolateRight: "clamp", extrapolateLeft: "clamp" });
            const y = interpolate(frame, [delay, delay + 0.4 * fps], [20, 0], { extrapolateRight: "clamp", extrapolateLeft: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) });
            return (
              <div key={i} style={{ width: i < 4 ? 270 : 360, background: `linear-gradient(135deg, ${eng.color}10, ${DARK2})`, border: `1px solid ${eng.color}30`, borderRadius: 14, padding: "20px 22px", opacity: o, translate: `0px ${y}px`, display: "flex", alignItems: "center", gap: 14 }}>
                <span style={{ fontSize: 36 }}>{eng.icon}</span>
                <div>
                  <div style={{ fontFamily: FONT, fontSize: 15, fontWeight: 600, color: WHITE }}>{eng.name}</div>
                  <div style={{ fontFamily: FONT, fontSize: 12, color: MUTED }}>{eng.desc}</div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
}

// Scene 9: CTA/Outro (38-42s)
function OutroScene() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const owlOp = interpolate(frame, [0, fps], [0, 1], { extrapolateRight: "clamp" });
  const owlScale = interpolate(frame, [0, fps], [0.5, 1], { extrapolateRight: "clamp", easing: Easing.spring({ damping: 100 }) });
  const textOp = interpolate(frame, [0.4 * fps, 1.2 * fps], [0, 1], { extrapolateRight: "clamp" });
  const ctaOp = interpolate(frame, [0.8 * fps, 1.6 * fps], [0, 1], { extrapolateRight: "clamp" });
  const pulse = interpolate(frame % (fps * 2), [0, fps, 2 * fps], [1, 1.04, 1], { extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ background: DARK, justifyContent: "center", alignItems: "center" }}>
      <GridBg opacity={0.5} />
      <GlowOrb x={700} y={250} size={600} color={ACCENT} opacity={0.25} />
      <GlowOrb x={1000} y={500} size={400} color={ACCENT2} opacity={0.2} />
      <div style={{ zIndex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 24 }}>
        <div style={{ opacity: owlOp, scale: String(owlScale), fontSize: 100, lineHeight: 1, filter: `drop-shadow(0 0 50px ${ACCENT}50)` }}>🦉</div>
        <h1 style={{ fontFamily: FONT, fontSize: 80, fontWeight: 800, color: WHITE, opacity: textOp, margin: 0, letterSpacing: "-2px" }}>
          Iron<span style={{ color: ACCENT }}>Eye</span>
        </h1>
        <p style={{ fontFamily: FONT, fontSize: 22, color: MUTED, opacity: textOp, margin: 0 }}>
          AI-Powered Website Security Intelligence
        </p>
        <div style={{ opacity: ctaOp, scale: String(pulse), background: `linear-gradient(135deg, ${ACCENT}, ${ACCENT2})`, padding: "16px 48px", borderRadius: 50, marginTop: 12 }}>
          <span style={{ fontFamily: FONT, fontSize: 22, fontWeight: 700, color: DARK }}>Secure Your Web Presence</span>
        </div>
        <p style={{ fontFamily: FONT, fontSize: 20, color: ACCENT, opacity: ctaOp, margin: 0, direction: "rtl" }}>
          احمِ موقعك بذكاء اصطناعي 🦉
        </p>
      </div>
    </AbsoluteFill>
  );
}

export const IronEyeShowcase: React.FC = () => {
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: DARK }}>
      <Sequence durationInFrames={3 * fps}><IntroScene /></Sequence>
      <Sequence from={3 * fps} durationInFrames={5 * fps}><DashboardScene /></Sequence>
      <Sequence from={8 * fps} durationInFrames={5 * fps}><ScanInputScene /></Sequence>
      <Sequence from={13 * fps} durationInFrames={6 * fps}><ScanProgressScene /></Sequence>
      <Sequence from={19 * fps} durationInFrames={6 * fps}><ResultsScene /></Sequence>
      <Sequence from={25 * fps} durationInFrames={5 * fps}><DefenseScene /></Sequence>
      <Sequence from={30 * fps} durationInFrames={4 * fps}><BilingualScene /></Sequence>
      <Sequence from={34 * fps} durationInFrames={4 * fps}><EnginesGridScene /></Sequence>
      <Sequence from={38 * fps} durationInFrames={4 * fps}><OutroScene /></Sequence>
    </AbsoluteFill>
  );
};
