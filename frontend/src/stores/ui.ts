import { create } from "zustand";
import { api } from "../services/api";

export interface Toast { id: number; kind: "success" | "error" | "info"; text: string }
export interface DefaultPrefs { quality: string; privacy: string; output_format: string }
export interface AuthUser { id?: number; name: string; email: string; is_demo?: boolean }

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
    if (v === null || v === undefined) localStorage.removeItem(k);
    else localStorage.setItem(k, JSON.stringify(v));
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
  authChecked: boolean;
  toggleCollapsed: () => void;
  setMobileOpen: (v: boolean) => void;
  toast: (kind: Toast["kind"], text: string) => void;
  dismiss: (id: number) => void;
  setLastRequest: (id: number) => void;
  setLastExecution: (id: number) => void;
  setDefaults: (d: DefaultPrefs) => void;
  signIn: (email: string, password: string) => Promise<{ ok: boolean; error?: string }>;
  signUp: (name: string, email: string, password: string) => Promise<{ ok: boolean; error?: string }>;
  enterDemo: () => Promise<{ ok: boolean; error?: string }>;
  signOut: () => Promise<void>;
  hydrateSession: () => Promise<void>;
  clearSession: () => void;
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
  authChecked: false,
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
  signIn: async (email, password) => {
    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !cleanEmail.includes("@")) return { ok: false, error: "Enter a valid email address." };
    if (!password) return { ok: false, error: "Enter your password." };
    try {
      const res = await api.auth.login(cleanEmail, password);
      write("nr.user", res.user);
      write("nr.token", res.token);
      write("nr.lastRequest", null);
      write("nr.lastExecution", null);
      set({ user: res.user, lastRequestId: null, lastExecutionId: null, authChecked: true });
      return { ok: true };
    } catch (e) {
      return { ok: false, error: e instanceof Error ? e.message : "Sign in failed." };
    }
  },
  signUp: async (name, email, password) => {
    const cleanName = name.trim();
    const cleanEmail = email.trim().toLowerCase();
    if (cleanName.length < 2) return { ok: false, error: "Name must be at least 2 characters." };
    if (!cleanEmail || !cleanEmail.includes("@")) return { ok: false, error: "Enter a valid email address." };
    if (password.length < 6) return { ok: false, error: "Password must be at least 6 characters." };
    try {
      const res = await api.auth.register(cleanName, cleanEmail, password);
      write("nr.user", res.user);
      write("nr.token", res.token);
      write("nr.lastRequest", null);
      write("nr.lastExecution", null);
      set({ user: res.user, lastRequestId: null, lastExecutionId: null, authChecked: true });
      return { ok: true };
    } catch (e) {
      return { ok: false, error: e instanceof Error ? e.message : "Registration failed." };
    }
  },
  enterDemo: async () => {
    try {
      const res = await api.auth.demo();
      write("nr.user", res.user);
      write("nr.token", res.token);
      write("nr.lastRequest", null);
      write("nr.lastExecution", null);
      set({ user: res.user, lastRequestId: null, lastExecutionId: null, authChecked: true });
      return { ok: true };
    } catch (e) {
      return { ok: false, error: e instanceof Error ? e.message : "Could not start demo session." };
    }
  },
  signOut: async () => {
    try {
      await api.auth.logout();
    } catch {
      /* ignore network errors on logout */
    }
    get().clearSession();
  },
  hydrateSession: async () => {
    if (!get().user && !read<string | null>("nr.token", null)) {
      set({ authChecked: true });
      return;
    }
    try {
      const res = await api.auth.me();
      write("nr.user", res.user);
      set({ user: res.user, authChecked: true });
    } catch {
      get().clearSession();
      set({ authChecked: true });
    }
  },
  clearSession: () => {
    write("nr.user", null);
    write("nr.token", null);
    write("nr.lastRequest", null);
    write("nr.lastExecution", null);
    set({ user: null, lastRequestId: null, lastExecutionId: null });
  },
}));
