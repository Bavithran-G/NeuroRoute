import { create } from "zustand";

export interface Toast { id: number; kind: "success" | "error" | "info"; text: string }
export interface DefaultPrefs { quality: string; privacy: string; output_format: string }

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
  toggleCollapsed: () => void;
  setMobileOpen: (v: boolean) => void;
  toast: (kind: Toast["kind"], text: string) => void;
  dismiss: (id: number) => void;
  setLastRequest: (id: number) => void;
  setLastExecution: (id: number) => void;
  setDefaults: (d: DefaultPrefs) => void;
}

let nextId = 1;

export const useUI = create<UIState>((set, get) => ({
  collapsed: read("nr.collapsed", false),
  mobileOpen: false,
  toasts: [],
  lastRequestId: read<number | null>("nr.lastRequest", null),
  lastExecutionId: read<number | null>("nr.lastExecution", null),
  defaults: read<DefaultPrefs>("nr.defaults", { quality: "balanced", privacy: "standard", output_format: "markdown" }),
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
}));
