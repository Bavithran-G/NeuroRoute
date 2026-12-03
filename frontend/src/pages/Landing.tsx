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

  function switchMode(next: AuthMode) {
    setMode(next);
    setError(null);
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const res = mode === "signin" ? signIn(email, password) : signUp(name, email, password);
    if (!res.ok) {
      setError(res.error ?? "Authentication failed.");
      return;
    }
    toast("success", mode === "signin" ? "Welcome back to NeuroRoute." : "Account created. Welcome to NeuroRoute.");
  }

  return (
    <div
      style={{ fontFamily: "'Plus Jakarta Sans', 'Inter', system-ui, sans-serif" }}
      className="min-h-screen w-full grid grid-cols-1 lg:grid-cols-2 relative overflow-hidden bg-ink-950"
    >
      {/* Subtle ambient glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-48 -left-24 h-[520px] w-[520px] rounded-full bg-violet/12 blur-[140px]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-48 right-0 h-[480px] w-[480px] rounded-full bg-violet-deep/15 blur-[140px]"
      />

      {/* Left Column: Logo, Product Name & Catchy Tagline */}
      <section className="relative z-10 flex flex-col justify-center px-10 py-16 sm:px-16 lg:px-20 xl:px-28 lg:border-r lg:border-ink-700/60">
        <div className="max-w-lg space-y-10 animate-fadeUp">
          <div className="flex items-center gap-5">
            <div className="rounded-2xl p-1.5 bg-gradient-to-br from-violet/45 to-ink-700 shadow-glow">
              <Logo size={64} animated />
            </div>
            <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight text-lav-50">
              Neuro<span className="text-violet-soft">Route</span>
            </h1>
          </div>

          <h2 className="text-3xl sm:text-4xl xl:text-[44px] font-semibold tracking-[-0.02em] leading-[1.2] text-lav-50">
            Don&apos;t just route intelligence.{" "}
            <span className="bg-gradient-to-r from-lav-200 via-violet-soft to-violet bg-clip-text text-transparent">
              Design, execute &amp; optimise
            </span>{" "}
            how intelligence works.
          </h2>
        </div>
      </section>

      {/* Right Column: Login & Sign Up */}
      <section className="relative z-10 flex items-center justify-center px-8 py-16 sm:px-14 lg:px-16">
        <div className="w-full max-w-md panel p-8 sm:p-10 border-ink-600/80 shadow-card animate-fadeUp">
          {/* Mode Switcher */}
          <div className="grid grid-cols-2 gap-1.5 rounded-xl bg-ink-900/90 p-1.5 border border-ink-600/70 mb-8" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={mode === "signin"}
              onClick={() => switchMode("signin")}
              className={`rounded-lg py-2.5 text-sm font-semibold tracking-wide transition-all ${
                mode === "signin"
                  ? "bg-violet/20 text-lav-50 shadow-[inset_0_0_0_1px_rgba(139,92,246,.5)]"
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
              className={`rounded-lg py-2.5 text-sm font-semibold tracking-wide transition-all ${
                mode === "signup"
                  ? "bg-violet/20 text-lav-50 shadow-[inset_0_0_0_1px_rgba(139,92,246,.5)]"
                  : "text-mute hover:text-lav-200"
              }`}
            >
              Sign Up
            </button>
          </div>

          <h3 className="text-xl font-semibold tracking-tight text-lav-50 mb-6">
            {mode === "signin" ? "Welcome back" : "Create your account"}
          </h3>

          <form onSubmit={handleSubmit} className="space-y-5" noValidate>
            {mode === "signup" && (
              <div className="space-y-2">
                <label htmlFor="auth-name" className="block text-xs font-medium tracking-wider uppercase text-lav-200">
                  Full Name
                </label>
                <div className="relative">
                  <User size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-lav-300/60" />
                  <input
                    id="auth-name"
                    type="text"
                    className="input pl-10 py-2.5 text-[15px]"
                    placeholder="Ada Lovelace"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    autoComplete="name"
                  />
                </div>
              </div>
            )}

            <div className="space-y-2">
              <label htmlFor="auth-email" className="block text-xs font-medium tracking-wider uppercase text-lav-200">
                Email Address
              </label>
              <div className="relative">
                <Mail size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-lav-300/60" />
                <input
                  id="auth-email"
                  type="email"
                  className="input pl-10 py-2.5 text-[15px]"
                  placeholder="you@domain.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  autoComplete="email"
                />
              </div>
            </div>

            <div className="space-y-2">
              <label htmlFor="auth-password" className="block text-xs font-medium tracking-wider uppercase text-lav-200">
                Password
              </label>
              <div className="relative">
                <Lock size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-lav-300/60" />
                <input
                  id="auth-password"
                  type="password"
                  className="input pl-10 py-2.5 text-[15px]"
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete={mode === "signin" ? "current-password" : "new-password"}
                />
              </div>
            </div>

            {error && (
              <div role="alert" className="rounded-lg border border-bad/40 bg-bad/10 px-3.5 py-2.5 text-[13px] text-bad">
                {error}
              </div>
            )}

            <button type="submit" className="btn-primary w-full py-3 text-[15px] font-semibold tracking-wide mt-2">
              {mode === "signin" ? "Sign In" : "Create Account"}
              <ArrowRight size={16} />
            </button>
          </form>

          <div className="mt-6 pt-6 border-t border-ink-600/60">
            <button
              type="button"
              onClick={() => {
                enterDemo();
                toast("info", "Entered NeuroRoute in local demo mode.");
              }}
              className="btn-ghost w-full py-2.5 text-[13.5px] font-medium"
            >
              Continue as Demo Researcher
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
