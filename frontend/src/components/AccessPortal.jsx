import { LogIn, Sparkles, UserPlus } from "lucide-react";
import { useMemo, useState } from "react";

function AccessPortal({ apiBase, onAuthenticated }) {
  const [mode, setMode] = useState("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [hint, setHint] = useState("");

  const isRegister = mode === "register";
  const title = useMemo(() => (isRegister ? "Create Access Account" : "Login to RealityOS"), [isRegister]);

  const resetMessages = () => {
    setError("");
    setHint("");
  };

  const switchMode = (nextMode) => {
    setMode(nextMode);
    resetMessages();
  };

  const onRegister = async (event) => {
    event.preventDefault();
    resetMessages();

    const cleanName = name.trim();
    const cleanEmail = email.trim().toLowerCase();
    const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail);

    if (cleanName.length < 2) {
      setError("Name must be at least 2 characters.");
      return;
    }
    if (!emailValid) {
      setError("Enter a valid email address.");
      return;
    }
    if (password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setBusy(true);
    try {
      const response = await fetch(`${apiBase}/api/v1/access/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: cleanName, email: cleanEmail, password }),
      });

      if (!response.ok) {
        if (response.status === 409) {
          setError("Account already exists for this email.");
        } else {
          setError(`Registration failed (HTTP ${response.status})`);
        }
        return;
      }

      const session = await response.json();
      onAuthenticated({ ...session, logged_at: new Date().toISOString() });
    } catch {
      setError("Network error. Backend is not reachable.");
    } finally {
      setBusy(false);
    }
  };

  const onLogin = async (event) => {
    event.preventDefault();
    resetMessages();

    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !password) {
      setError("Email and password are required.");
      return;
    }

    setBusy(true);
    try {
      const response = await fetch(`${apiBase}/api/v1/access/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: cleanEmail, password }),
      });

      if (!response.ok) {
        if (response.status === 401) {
          setError("Invalid email or password.");
        } else {
          setError(`Login failed (HTTP ${response.status})`);
        }
        return;
      }

      const session = await response.json();
      onAuthenticated({ ...session, logged_at: new Date().toISOString() });
    } catch {
      setError("Network error. Backend is not reachable.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto flex min-h-screen max-w-[1280px] items-center p-4 sm:p-8">
      <section className="grid w-full gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-panel p-8 shadow-glass">
          <div className="absolute -right-20 -top-20 h-60 w-60 rounded-full bg-accent/20 blur-3xl" />
          <div className="absolute -bottom-24 -left-24 h-72 w-72 rounded-full bg-warning/20 blur-3xl" />
          <div className="relative">
            <p className="font-mono text-xs uppercase tracking-[0.3em] text-muted">RealityOS Platform Access</p>
            <h1 className="mt-2 font-display text-4xl font-bold leading-tight sm:text-5xl">Perceive. Predict. Decide.</h1>
            <p className="mt-4 max-w-xl text-sm leading-relaxed text-white/80">
              Register once, log in, and move directly into the live decision dashboard with predictions, explainability,
              security controls, and voice operations.
            </p>

            <div className="mt-8 grid gap-3 sm:grid-cols-3">
              <div className="rounded-2xl border border-white/10 bg-canvas/70 p-3">
                <p className="text-xs font-mono uppercase tracking-[0.15em] text-muted">Perception</p>
                <p className="mt-1 text-sm text-white">Live crowd telemetry</p>
              </div>
              <div className="rounded-2xl border border-white/10 bg-canvas/70 p-3">
                <p className="text-xs font-mono uppercase tracking-[0.15em] text-muted">Prediction</p>
                <p className="mt-1 text-sm text-white">2-minute forecast</p>
              </div>
              <div className="rounded-2xl border border-white/10 bg-canvas/70 p-3">
                <p className="text-xs font-mono uppercase tracking-[0.15em] text-muted">Voice Ops</p>
                <p className="mt-1 text-sm text-white">Command and narration</p>
              </div>
            </div>
          </div>
        </div>

        <div className="rounded-3xl border border-white/10 bg-panel2 p-6 shadow-glass sm:p-8">
          <div className="mb-5 flex rounded-2xl border border-white/10 bg-canvas/70 p-1">
            <button
              type="button"
              className={`w-1/2 rounded-xl px-3 py-2 text-sm font-semibold transition ${
                !isRegister ? "bg-accent text-canvas" : "text-muted hover:text-white"
              }`}
              onClick={() => switchMode("login")}
            >
              Login
            </button>
            <button
              type="button"
              className={`w-1/2 rounded-xl px-3 py-2 text-sm font-semibold transition ${
                isRegister ? "bg-accent text-canvas" : "text-muted hover:text-white"
              }`}
              onClick={() => switchMode("register")}
            >
              Register
            </button>
          </div>

          <h2 className="mb-2 font-display text-2xl font-semibold">{title}</h2>
          <p className="mb-6 text-sm text-muted">
            {isRegister ? "Create your project access and enter dashboard." : "Continue to the full RealityOS view."}
          </p>

          <form className="grid gap-3" onSubmit={isRegister ? onRegister : onLogin}>
            {isRegister ? (
              <label className="grid gap-1">
                <span className="text-xs text-muted">Full Name</span>
                <input
                  type="text"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="Your name"
                  className="rounded-xl border border-white/15 bg-canvas px-3 py-2 text-sm text-white outline-none transition focus:border-accent"
                  autoComplete="name"
                />
              </label>
            ) : null}

            <label className="grid gap-1">
              <span className="text-xs text-muted">Email</span>
              <input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@example.com"
                className="rounded-xl border border-white/15 bg-canvas px-3 py-2 text-sm text-white outline-none transition focus:border-accent"
                autoComplete="email"
              />
            </label>

            <label className="grid gap-1">
              <span className="text-xs text-muted">Password</span>
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="******"
                className="rounded-xl border border-white/15 bg-canvas px-3 py-2 text-sm text-white outline-none transition focus:border-accent"
                autoComplete={isRegister ? "new-password" : "current-password"}
              />
            </label>

            {isRegister ? (
              <label className="grid gap-1">
                <span className="text-xs text-muted">Confirm Password</span>
                <input
                  type="password"
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  placeholder="******"
                  className="rounded-xl border border-white/15 bg-canvas px-3 py-2 text-sm text-white outline-none transition focus:border-accent"
                  autoComplete="new-password"
                />
              </label>
            ) : null}

            <button
              type="submit"
              className="mt-2 inline-flex items-center justify-center gap-2 rounded-xl bg-accent px-4 py-2 text-sm font-semibold text-canvas transition hover:brightness-105 disabled:opacity-70"
              disabled={busy}
            >
              {isRegister ? <UserPlus size={16} /> : <LogIn size={16} />}
              {busy ? "Please wait..." : isRegister ? "Register & Enter" : "Login & Enter"}
            </button>

            {error ? <p className="text-xs text-danger">{error}</p> : null}
            {hint ? <p className="text-xs text-accent">{hint}</p> : null}
          </form>

          <div className="mt-5 rounded-xl border border-white/10 bg-canvas/70 p-3">
            <p className="flex items-center gap-2 text-xs font-mono uppercase tracking-[0.18em] text-muted">
              <Sparkles size={14} />
              Smooth Demo Tip
            </p>
            <p className="mt-1 text-xs text-white/85">
              After entry, open Admin Console and then start Voice Control to run commands hands-free.
            </p>
          </div>
        </div>
      </section>
    </main>
  );
}

export default AccessPortal;
