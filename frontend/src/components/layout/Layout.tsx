import {
  Activity, BarChart3, Boxes, ChevronsLeft, ChevronsRight, GitCompareArrows, History, LayoutDashboard, LogOut, Menu, PlusCircle, Settings, X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { api } from "../../services/api";
import { useUI } from "../../stores/ui";
import { Toasts } from "../shared/ui";

export function Logo({ size = 30, animated = false }: { size?: number; animated?: boolean }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" fill="none" aria-label="NeuroRoute logo">
      <defs>
        <linearGradient id="nr-g" x1="8" y1="8" x2="56" y2="56">
          <stop stopColor="#C4B5FD" />
          <stop offset=".55" stopColor="#8B5CF6" />
          <stop offset="1" stopColor="#6D28D9" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="14" fill="#0D0B18" stroke="#29233B" />
      <path d="M14 44 C22 44 22 20 32 20 S42 44 50 44" stroke="url(#nr-g)" strokeWidth="3.2" strokeLinecap="round" strokeDasharray={animated ? "6 3" : undefined}>
        {animated && <animate attributeName="stroke-dashoffset" from="18" to="0" dur="1.2s" repeatCount="indefinite" />}
      </path>
      <path d="M14 20 C24 20 26 32 32 32 S40 20 50 20" stroke="#A78BFA" strokeOpacity=".45" strokeWidth="2.2" strokeLinecap="round" strokeDasharray="2 4" />
      <circle cx="14" cy="44" r="4.2" fill="#C4B5FD" />
      <circle cx="32" cy="32" r="5" fill="#8B5CF6" />
      <circle cx="32" cy="32" r="9" stroke="#8B5CF6" strokeOpacity=".35" strokeWidth="1.5" />
      <circle cx="50" cy="44" r="4.2" fill="#6D28D9" stroke="#C4B5FD" strokeWidth="1.5" />
      <circle cx="50" cy="20" r="3" fill="#A78BFA" fillOpacity=".6" />
      <circle cx="14" cy="20" r="3" fill="#A78BFA" fillOpacity=".6" />
    </svg>
  );
}

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/new", label: "New Request", icon: PlusCircle },
  { to: "/workspace", label: "Strategy Workspace", icon: GitCompareArrows },
  { to: "/monitor", label: "Execution Monitor", icon: Activity },
  { to: "/history", label: "Execution History", icon: History },
  { to: "/analytics", label: "Performance Analytics", icon: BarChart3 },
  { to: "/registry", label: "Model & Capability Registry", icon: Boxes },
  { to: "/settings", label: "Settings", icon: Settings },
];

function useMode() {
  const [mode, setMode] = useState<string | null>(null);
  useEffect(() => {
    api.providerHealth().then((h) => setMode(h.mode)).catch(() => setMode("offline"));
  }, []);
  return mode;
}

function SidebarBody({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  const mode = useMode();
  const { toggleCollapsed, user, signOut } = useUI();
  return (
    <div className="flex h-full flex-col">
      <div className={`flex items-center gap-2.5 px-4 h-16 border-b border-ink-600/70 ${collapsed ? "justify-center px-0" : ""}`}>
        <Logo size={30} />
        {!collapsed && (
          <div className="leading-tight">
            <div className="text-[15px] font-semibold tracking-tight">Neuro<span className="text-violet-soft">Route</span></div>
            <div className="text-[10.5px] text-mute-dim tracking-wide">Adaptive Orchestration Engine</div>
          </div>
        )}
      </div>
      <nav className="flex-1 px-2.5 py-3 space-y-0.5 overflow-y-auto">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} onClick={onNavigate} title={collapsed ? label : undefined}
            className={({ isActive }) =>
              `group relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition-colors ${collapsed ? "justify-center" : ""} ${
                isActive ? "bg-violet/10 text-lav-50 shadow-[inset_0_0_0_1px_rgba(139,92,246,.35)]" : "text-mute hover:text-lav-50 hover:bg-ink-750"}`}>
            {({ isActive }) => (
              <>
                {isActive && <span className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r bg-violet" />}
                <Icon size={16} className={isActive ? "text-violet-soft" : "text-mute-dim group-hover:text-lav-200"} />
                {!collapsed && <span className="truncate">{label}</span>}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <div className="p-3 border-t border-ink-600/70 space-y-2">
        {!collapsed && mode && (
          <div className="rounded-lg border border-ink-600 bg-ink-850 px-2.5 py-2 text-[11px]">
            <div className="flex items-center gap-1.5">
              <span className={`h-1.5 w-1.5 rounded-full ${mode === "offline" ? "bg-bad" : mode === "llm-enabled" ? "bg-ok" : "bg-info"}`} />
              <span className="text-lav-200 font-medium">{mode === "deterministic-demo" ? "Deterministic mode" : mode === "llm-enabled" ? "LLM providers enabled" : "Backend offline"}</span>
            </div>
            {mode === "deterministic-demo" && <div className="text-mute-dim mt-0.5">No LLM configured — local components only.</div>}
          </div>
        )}
        {user && (
          <div className={`flex items-center gap-2 rounded-lg border border-ink-600/70 bg-ink-850 px-2.5 py-2 ${collapsed ? "justify-center px-0" : "justify-between"}`}>
            {!collapsed && (
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="truncate text-[12px] font-medium text-lav-50">{user.name}</span>
                  {user.is_demo && (
                    <span className="rounded border border-warn/40 bg-warn/10 px-1 py-0 text-[9.5px] font-semibold uppercase tracking-wider text-warn">
                      DEMO
                    </span>
                  )}
                </div>
                <div className="truncate text-[10.5px] text-mute-dim">{user.email}</div>
              </div>
            )}
            <button
              onClick={() => void signOut()}
              title="Sign out"
              aria-label="Sign out"
              className="rounded-md p-1.5 text-mute-dim hover:text-lav-50 hover:bg-ink-750 shrink-0"
            >
              <LogOut size={14} />
            </button>
          </div>
        )}
        <button onClick={toggleCollapsed} className="hidden lg:flex w-full items-center justify-center gap-2 rounded-lg py-1.5 text-[12px] text-mute-dim hover:text-lav-200 hover:bg-ink-750" aria-label="Toggle sidebar">
          {collapsed ? <ChevronsRight size={15} /> : (<><ChevronsLeft size={15} /> Collapse</>)}
        </button>
      </div>
    </div>
  );
}

export default function Layout() {
  const { collapsed, mobileOpen, setMobileOpen } = useUI();
  const loc = useLocation();
  useEffect(() => setMobileOpen(false), [loc.pathname, setMobileOpen]);
  return (
    <div className="flex h-full">
      <aside className={`hidden lg:block shrink-0 border-r border-ink-600/70 bg-ink-900/95 transition-[width] duration-200 ${collapsed ? "w-[68px]" : "w-[244px]"}`}>
        <SidebarBody collapsed={collapsed} />
      </aside>
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-40">
          <div className="absolute inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <aside className="absolute left-0 top-0 bottom-0 w-[260px] bg-ink-900 border-r border-ink-600 animate-fadeUp">
            <button className="absolute right-3 top-5 text-mute" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18} /></button>
            <SidebarBody collapsed={false} onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}
      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="lg:hidden flex items-center gap-3 h-14 px-4 border-b border-ink-600/70 bg-ink-900/90 sticky top-0 z-30 backdrop-blur">
          <button onClick={() => setMobileOpen(true)} aria-label="Open menu" className="text-lav-200"><Menu size={20} /></button>
          <Logo size={24} />
          <span className="font-semibold text-sm">Neuro<span className="text-violet-soft">Route</span></span>
        </div>
        <div className="mx-auto max-w-[1440px] px-4 md:px-7 py-6">
          <Outlet />
        </div>
      </main>
      <Toasts />
    </div>
  );
}
