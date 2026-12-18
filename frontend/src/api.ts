/* eslint-disable @typescript-eslint/no-explicit-any */
export type User = { id: string; name: string; role: string; title?: string; avatar?: string };

// deep link: http://localhost:8010/?as=OFF-01#/queue logs in as that persona
const asParam = new URLSearchParams(window.location.search).get("as");
if (asParam) localStorage.setItem("moto.user", asParam);
let currentUser = localStorage.getItem("moto.user") || "";
export const setApiUser = (id: string) => {
  currentUser = id;
  if (id) localStorage.setItem("moto.user", id);
  else localStorage.removeItem("moto.user");
};
export const getApiUser = () => currentUser;

export class ApiError extends Error {
  status: number;
  detail: any;
  constructor(status: number, detail: any) {
    super(typeof detail === "string" ? detail : detail?.message || JSON.stringify(detail));
    this.status = status;
    this.detail = detail;
  }
}

export async function api<T = any>(path: string, opts: { method?: string; body?: any; as?: string } = {}): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method: opts.method || (opts.body ? "POST" : "GET"),
    headers: { "Content-Type": "application/json", "X-User": opts.as ?? currentUser },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) throw new ApiError(res.status, data?.detail ?? data);
  return data as T;
}

export const inr = (n: number | null | undefined) =>
  n == null ? "-" : "₹" + Math.round(n).toLocaleString("en-IN");

export const fmtDate = (iso?: string | null) =>
  iso ? new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "-";

export const fmtTime = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "-";
