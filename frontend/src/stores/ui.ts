import { create } from "zustand";

export interface Toast { id: number; kind: "success" | "error" | "info"; text: string }
export interface DefaultPrefs { quality: string; privacy: string; output_format: string }
export interface AuthUser { name: string; email: string }
interface StoredAccount extends AuthUser { password: string }

const read = <T,>(k: string, d: T): T => {
  try {
    const v = localStorage.getItem(k);
    return v ? (JSON.parse(v) as T) : d;
  } catch {
    return d;
  }
};
const write = (k: string, v: unknown) => {
  try {
    localStorage.setItem(k, JSON.stringify(v));
  } catch {
    /* storage unavailable: keep in memory only */
  }
};

interface UIState {
  collapsed: boolean;
  mobileOpen: boolean;
  toasts: Toast[];
  lastRequestId: number | null;
  lastExecutionId: number | null;
  defaults: DefaultPrefs;
  user: AuthUser | null;
  toggleCollapsed: () => void;
  setMobileOpen: (v: boolean) => void;
  toast: (kind: Toast["kind"], text: string) => void;
  dismiss: (id: number) => void;
  setLastRequest: (id: number) => void;
  setLastExecution: (id: number) => void;
  setDefaults: (d: DefaultPrefs) => void;
  signIn: (email: string, password: string) => { ok: boolean; error?: string };
  signUp: (name: string, email: string, password: string) => { ok: boolean; error?: string };
  enterDemo: () => void;
  signOut: () => void;
}

let nextId = 1;

export const useUI = create<UIState>((set, get) => ({
  collapsed: read("nr.collapsed", false),
  mobileOpen: false,
  toasts: [],
  lastRequestId: read<number | null>("nr.lastRequest", null),
  lastExecutionId: read<number | null>("nr.lastExecution", null),
  defaults: read<DefaultPrefs>("nr.defaults", { quality: "balanced", privacy: "standard", output_format: "markdown" }),
  user: read<AuthUser | null>("nr.user", null),
  toggleCollapsed: () => {
    const v = !get().collapsed;
    write("nr.collapsed", v);
    set({ collapsed: v });
  },
  setMobileOpen: (v) => set({ mobileOpen: v }),
  toast: (kind, text) => {
    const id = nextId++;
    set({ toasts: [...get().toasts, { id, kind, text }] });
    setTimeout(() => get().dismiss(id), kind === "error" ? 7000 : 4000);
  },
  dismiss: (id) => set({ toasts: get().toasts.filter((t) => t.id !== id) }),
  setLastRequest: (id) => {
    write("nr.lastRequest", id);
    set({ lastRequestId: id });
  },
  setLastExecution: (id) => {
    write("nr.lastExecution", id);
    set({ lastExecutionId: id });
  },
  setDefaults: (d) => {
    write("nr.defaults", d);
    set({ defaults: d });
  },
  signIn: (email, password) => {
    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !cleanEmail.includes("@")) return { ok: false, error: "Enter a valid email address." };
    if (password.length < 4) return { ok: false, error: "Password must be at least 4 characters." };
    const accounts = read<StoredAccount[]>("nr.accounts", []);
    const match = accounts.find((a) => a.email === cleanEmail);
    if (match && match.password !== password) {
      return { ok: false, error: "Incorrect password for this account." };
    }
    const user: AuthUser = match
      ? { name: match.name, email: match.email }
      : { name: cleanEmail.split("@")[0], email: cleanEmail };
    write("nr.user", user);
    set({ user });
    return { ok: true };
  },
  signUp: (name, email, password) => {
    const cleanName = name.trim();
    const cleanEmail = email.trim().toLowerCase();
    if (cleanName.length < 2) return { ok: false, error: "Enter your full name." };
    if (!cleanEmail || !cleanEmail.includes("@")) return { ok: false, error: "Enter a valid email address." };
    if (password.length < 4) return { ok: false, error: "Password must be at least 4 characters." };
    const accounts = read<StoredAccount[]>("nr.accounts", []);
    if (accounts.some((a) => a.email === cleanEmail)) {
      return { ok: false, error: "An account with this email already exists. Please sign in." };
    }
    const next = [...accounts, { name: cleanName, email: cleanEmail, password }];
    write("nr.accounts", next);
    const user: AuthUser = { name: cleanName, email: cleanEmail };
    write("nr.user", user);
    set({ user });
    return { ok: true };
  },
  enterDemo: () => {
    const user: AuthUser = { name: "Local Researcher", email: "demo@neuroroute.local" };
    write("nr.user", user);
    set({ user });
  },
  signOut: () => {
    write("nr.user", null);
    set({ user: null });
  },
}));
