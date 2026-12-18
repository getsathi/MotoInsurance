/* eslint-disable @typescript-eslint/no-explicit-any */
import { createContext, ReactNode, useCallback, useContext, useState } from "react";
import { CheckCircle2, AlertTriangle, XCircle, Info, Loader2 } from "lucide-react";

export function Panel({ title, icon, right, children, className = "", glow }: {
  title?: ReactNode; icon?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; glow?: "cyan" | "violet" | "pink" | "lime";
}) {
  return (
    <section className={`panel ${glow ? "glow-" + glow : ""} ${className}`}>
      {title && (
        <header className="panel-head">
          <div className="panel-title">{icon}<span>{title}</span></div>
          {right && <div className="panel-right">{right}</div>}
        </header>
      )}
      <div className="panel-body">{children}</div>
    </section>
  );
}

export function Chip({ children, tone = "slate", title }: { children: ReactNode; tone?: string; title?: string }) {
  return <span className={`chip chip-${tone}`} title={title}>{children}</span>;
}

export const statusTone = (s?: string) =>
  ({
    "Renewal In Progress": "cyan", Renewed: "lime", Lapsing: "pink", Lapsed: "pink", "Not started": "slate", Active: "slate",
    Renew: "lime", "Follow up": "amber", Decline: "pink", None: "slate", Open: "cyan", Completed: "lime", Closed: "pink",
  } as Record<string, string>)[s || ""] || "slate";

export function Stat({ label, value, sub, tone = "cyan", icon, onClick, active }: { label: string; value: ReactNode; sub?: ReactNode; tone?: string; icon?: ReactNode; onClick?: () => void; active?: boolean }) {
  const inner = (
    <>
      <div className="stat-top">{icon}<span>{label}</span>{onClick && <span className="stat-go">{active ? "showing" : "view"} ›</span>}</div>
      <div className="stat-value">{value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </>
  );
  return onClick
    ? <button type="button" className={`stat stat-${tone} stat-click${active ? " stat-on" : ""}`} onClick={onClick} aria-pressed={!!active} title={`Show ${label.toLowerCase()}`}>{inner}</button>
    : <div className={`stat stat-${tone}`}>{inner}</div>;
}

/** Circular countdown gauge: days to expiry against a 0-90 scale, window band highlighted. */
export function DaysRing({ days, size = 64, min = 30, max = 60 }: { days: number; size?: number; min?: number; max?: number }) {
  const r = size / 2 - 6, c = 2 * Math.PI * r;
  const frac = Math.max(0, Math.min(1, days / 90));
  const inWin = days >= min && days <= max;
  const color = days < min ? "var(--pink)" : inWin ? "var(--cyan)" : "var(--violet)";
  return (
    <div className="ring" style={{ width: size, height: size }}>
      <svg width={size} height={size}>
        <circle cx={size / 2} cy={size / 2} r={r} className="ring-track" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} className="ring-val"
          strokeDasharray={`${c * frac} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      </svg>
      <div className="ring-label"><b style={{ color }}>{days}</b><small>days</small></div>
    </div>
  );
}

export function Bar({ value, max = 100, tone = "cyan" }: { value: number; max?: number; tone?: string }) {
  return <div className="bar"><div className={`bar-fill bar-${tone}`} style={{ width: `${Math.min(100, (value / max) * 100)}%` }} /></div>;
}

export function Btn({ children, onClick, variant = "primary", disabled, busy, icon, small, title, type }: {
  children?: ReactNode; onClick?: () => void; variant?: "primary" | "ghost" | "danger" | "success" | "violet";
  disabled?: boolean; busy?: boolean; icon?: ReactNode; small?: boolean; title?: string; type?: "button" | "submit";
}) {
  return (
    <button type={type || "button"} title={title} className={`btn btn-${variant} ${small ? "btn-sm" : ""}`} disabled={disabled || busy} onClick={onClick}>
      {busy ? <Loader2 size={15} className="spin" /> : icon}
      {children && <span>{children}</span>}
    </button>
  );
}

export function AiBadge({ source, model, latency }: { source?: string; model?: string; latency?: number }) {
  if (!source) return null;
  const live = source === "live";
  return (
    <span className={`ai-badge ${live ? "live" : "fb"}`} title={model}>
      <span className="dot" />{live ? `LLM · ${model}` : "Template engine (LLM offline)"}{latency != null && ` · ${latency} ms`}
    </span>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

/* ---------------- toasts ---------------- */
type Toast = { id: number; kind: "ok" | "warn" | "err" | "info"; text: string };
const ToastCtx = createContext<(kind: Toast["kind"], text: string) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastHost({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const push = useCallback((kind: Toast["kind"], text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, kind, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);
  const icon = { ok: <CheckCircle2 size={16} />, warn: <AlertTriangle size={16} />, err: <XCircle size={16} />, info: <Info size={16} /> };
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts">
        {toasts.map((t) => <div key={t.id} className={`toast toast-${t.kind}`}>{icon[t.kind]}<span>{t.text}</span></div>)}
      </div>
    </ToastCtx.Provider>
  );
}

export const errText = (e: any) => (e?.detail?.message ? e.detail.message : e?.message || String(e));

/** Company wordmark: koVAI Insurance Company (the "AI" in Kovai is the point). */
export function Kovai({ size = 18 }: { size?: number }) {
  return <span className="kovai" style={{ fontSize: size }}>ko<b>VAI</b></span>;
}

/** TCS logo (frontend/public/tcs-logo.*); falls back to a text badge if the file is missing. */
export function TcsLogo({ height = 22 }: { height?: number }) {
  const [src, setSrc] = useState("/tcs-logo.png");
  const [failed, setFailed] = useState(false);
  if (failed) return <span className="tcs-text" style={{ fontSize: height * 0.7 }}>tcs</span>;
  return <img className="tcs-logo" src={src} alt="Tata Consultancy Services" style={{ height }}
    onError={() => setFailed(true)} />;
}
