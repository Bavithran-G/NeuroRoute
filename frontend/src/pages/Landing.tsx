import { ArrowRight, Lock, Mail, User } from "lucide-react";
import { FormEvent, useState } from "react";
import { Logo } from "../components/layout/Layout";
import { useUI } from "../stores/ui";

type AuthMode = "signin" | "signup";

export default function Landing() {
  const { signIn, signUp, enterDemo, toast } = useUI();
  const [mode, setMode] = useState<AuthMode>("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function switchMode(next: AuthMode) {
    setMode(next);
    setError(null);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = mode === "signin" ? await signIn(email, password) : await signUp(name, email, password);
      if (!res.ok) {
        setError(res.error ?? "Authentication failed.");
        return;
      }
      toast("success", mode === "signin" ? "Welcome back to NeuroRoute." : "Account created. Welcome to NeuroRoute.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      style={{ fontFamily: "'Inter', system-ui, sans-serif" }}
      className="min-h-screen w-full relative overflow-hidden bg-ink-950 flex items-center justify-center px-6 py-12 sm:px-10 lg:px-14"
    >
      {/* Subtle architectural dot grid for depth */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 opacity-[0.035]"
        style={{
          backgroundImage: "radial-gradient(#C4B5FD 1px, transparent 1px)",
          backgroundSize: "28px 28px",
        }}
      />

      {/* Lightweight ambient violet orbs */}
      <div
        aria-hidden="true"
        className="animate-nr-orb-1 pointer-events-none absolute -top-44 -left-24 h-[520px] w-[520px] rounded-full bg-violet/[0.11] blur-[140px]"
      />
      <div
        aria-hidden="true"
        className="animate-nr-orb-2 pointer-events-none absolute -bottom-44 -right-16 h-[480px] w-[480px] rounded-full bg-violet-deep/[0.14] blur-[140px]"
      />

      {/* Seamless split-screen container */}
      <div className="relative z-10 w-full max-w-[1180px] mx-auto grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
        {/* Left Column: Logo, Product Name & Headline */}
        <section className="lg:col-span-7 flex flex-col justify-center">
          <div className="max-w-xl space-y-9">
            <div className="animate-nr-logo flex items-center gap-4">
              <div className="relative rounded-2xl p-[1px] bg-gradient-to-br from-violet-soft/40 via-white/10 to-transparent shadow-[0_8px_32px_-8px_rgba(139,92,246,0.35)]">
                <div className="rounded-[15px] bg-ink-900/90 p-1">
                  <Logo size={56} animated />
                </div>
              </div>
              <h1
                style={{ fontFamily: "'Manrope', 'Inter', system-ui, sans-serif" }}
                className="text-3xl sm:text-4xl font-extrabold tracking-[-0.03em] text-lav-50"
              >
                Neuro
                <span className="bg-gradient-to-r from-lav-200 to-violet-soft bg-clip-text text-transparent">
                  Route
                </span>
              </h1>
            </div>

            <h2
              style={{ fontFamily: "'Manrope', 'Inter', system-ui, sans-serif" }}
              className="animate-nr-headline text-3xl sm:text-[42px] xl:text-[48px] font-bold tracking-[-0.03em] leading-[1.14] text-lav-50"
            >
              Don&apos;t just route intelligence.{" "}
              <span className="bg-gradient-to-r from-lav-200 via-violet-soft to-violet bg-clip-text text-transparent">
                Design, execute &amp; optimise
              </span>{" "}
              how intelligence works.
            </h2>
          </div>
        </section>

        {/* Right Column: Refined Auth Card */}
        <section className="lg:col-span-5 flex items-center justify-center lg:justify-end">
          <div className="animate-nr-card w-full max-w-[420px] rounded-2xl border border-white/[0.08] bg-ink-900/75 backdrop-blur-xl p-7 sm:p-9 shadow-[0_1px_0_0_rgba(255,255,255,0.06)_inset,0_24px_64px_-16px_rgba(0,0,0,0.75)]">
            {/* Segmented Mode Switcher */}
            <div
              className="grid grid-cols-2 gap-1 rounded-xl bg-ink-950/80 p-1 border border-white/[0.06] mb-7"
              role="tablist"
            >
              <button
                type="button"
                role="tab"
                aria-selected={mode === "signin"}
                onClick={() => switchMode("signin")}
                className={`rounded-lg py-2 text-[13.5px] font-semibold tracking-wide transition-all duration-200 ${
                  mode === "signin"
                    ? "bg-violet/20 text-lav-50 shadow-[inset_0_0_0_1px_rgba(139,92,246,0.45),0_2px_10px_-2px_rgba(139,92,246,0.3)]"
                    : "text-mute hover:text-lav-200"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "signup"}
                onClick={() => switchMode("signup")}
                className={`rounded-lg py-2 text-[13.5px] font-semibold tracking-wide transition-all duration-200 ${
                  mode === "signup"
                    ? "bg-violet/20 text-lav-50 shadow-[inset_0_0_0_1px_rgba(139,92,246,0.45),0_2px_10px_-2px_rgba(139,92,246,0.3)]"
                    : "text-mute hover:text-lav-200"
                }`}
              >
                Sign Up
              </button>
            </div>

            <h3
              style={{ fontFamily: "'Manrope', 'Inter', system-ui, sans-serif" }}
              className="text-xl font-bold tracking-[-0.02em] text-lav-50 mb-6"
            >
              {mode === "signin" ? "Welcome back" : "Create your account"}
            </h3>

            <form onSubmit={handleSubmit} className="space-y-4.5 space-y-4" noValidate>
              {mode === "signup" && (
                <div className="space-y-1.5">
                  <label htmlFor="auth-name" className="block text-[11.5px] font-semibold tracking-wider uppercase text-lav-200/90">
                    Full Name
                  </label>
                  <div className="relative group">
                    <User
                      size={15}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 text-mute-dim transition-colors duration-200 group-focus-within:text-violet-soft"
                    />
                    <input
                      id="auth-name"
                      type="text"
                      className="w-full rounded-xl border border-white/[0.08] bg-ink-950/75 pl-10 pr-3.5 py-2.5 text-[14.5px] text-lav-50 placeholder:text-mute-faint transition-all duration-200 hover:border-white/[0.15] focus:border-violet/70 focus:bg-ink-950 focus:outline-none focus:ring-2 focus:ring-violet/25"
                      placeholder="Ada Lovelace"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      autoComplete="name"
                    />
                  </div>
                </div>
              )}

              <div className="space-y-1.5">
                <label htmlFor="auth-email" className="block text-[11.5px] font-semibold tracking-wider uppercase text-lav-200/90">
                  Email Address
                </label>
                <div className="relative group">
                  <Mail
                    size={15}
                    className="absolute left-3.5 top-1/2 -translate-y-1/2 text-mute-dim transition-colors duration-200 group-focus-within:text-violet-soft"
                  />
                  <input
                    id="auth-email"
                    type="email"
                    className="w-full rounded-xl border border-white/[0.08] bg-ink-950/75 pl-10 pr-3.5 py-2.5 text-[14.5px] text-lav-50 placeholder:text-mute-faint transition-all duration-200 hover:border-white/[0.15] focus:border-violet/70 focus:bg-ink-950 focus:outline-none focus:ring-2 focus:ring-violet/25"
                    placeholder="you@domain.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    autoComplete="email"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="auth-password" className="block text-[11.5px] font-semibold tracking-wider uppercase text-lav-200/90">
                  Password
                </label>
                <div className="relative group">
                  <Lock
                    size={15}
                    className="absolute left-3.5 top-1/2 -translate-y-1/2 text-mute-dim transition-colors duration-200 group-focus-within:text-violet-soft"
                  />
                  <input
                    id="auth-password"
                    type="password"
                    className="w-full rounded-xl border border-white/[0.08] bg-ink-950/75 pl-10 pr-3.5 py-2.5 text-[14.5px] text-lav-50 placeholder:text-mute-faint transition-all duration-200 hover:border-white/[0.15] focus:border-violet/70 focus:bg-ink-950 focus:outline-none focus:ring-2 focus:ring-violet/25"
                    placeholder="••••••••"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete={mode === "signin" ? "current-password" : "new-password"}
                  />
                </div>
              </div>

              {error && (
                <div role="alert" className="rounded-xl border border-bad/40 bg-bad/10 px-3.5 py-2.5 text-[13px] text-bad">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={busy}
                className="group w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-b from-violet to-violet-deep py-3 px-4 text-[14.5px] font-semibold tracking-wide text-white shadow-[0_1px_0_0_rgba(255,255,255,0.2)_inset,0_8px_24px_-8px_rgba(139,92,246,0.75)] transition-all duration-200 hover:brightness-110 hover:-translate-y-[1px] active:translate-y-0 disabled:opacity-50 disabled:pointer-events-none mt-2"
              >
                {busy ? "Authenticating…" : mode === "signin" ? "Sign In" : "Create Account"}
                <ArrowRight size={16} className="transition-transform duration-200 group-hover:translate-x-0.5" />
              </button>
            </form>

            <div className="mt-6 pt-5 border-t border-white/[0.07]">
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  setError(null);
                  try {
                    const res = await enterDemo();
                    if (!res.ok) setError(res.error ?? "Could not start demo.");
                    else toast("info", "Entered NeuroRoute in isolated DEMO mode.");
                  } finally {
                    setBusy(false);
                  }
                }}
                className="w-full inline-flex items-center justify-center rounded-xl border border-white/[0.08] bg-white/[0.02] py-2.5 px-4 text-[13.5px] font-medium text-lav-200 transition-all duration-200 hover:border-violet/45 hover:bg-violet/[0.08] hover:text-lav-50 disabled:opacity-50"
              >
                Continue as Demo Researcher
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
