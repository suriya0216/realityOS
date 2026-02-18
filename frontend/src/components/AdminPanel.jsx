import { useEffect, useMemo, useState } from "react";

const storageKey = "realityos_admin_session";

function AdminPanel({ apiBase }) {
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const [alerts, setAlerts] = useState([]);
  const [inspection, setInspection] = useState(null);
  const [modeState, setModeState] = useState(null);
  const [requestedMode, setRequestedMode] = useState("auto");
  const [commandInfo, setCommandInfo] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loggedIn = Boolean(token);
  const expirationLabel = useMemo(() => {
    if (!expiresAt) {
      return "";
    }
    return new Date(expiresAt).toLocaleString();
  }, [expiresAt]);
  const postureTone = useMemo(() => {
    const status = inspection?.overall_status;
    if (status === "fail") return "text-danger";
    if (status === "warn") return "text-warning";
    return "text-accent";
  }, [inspection]);

  useEffect(() => {
    const saved = window.localStorage.getItem(storageKey);
    if (!saved) {
      return;
    }

    try {
      const parsed = JSON.parse(saved);
      if (parsed.token && parsed.expires_at && new Date(parsed.expires_at) > new Date()) {
        setToken(parsed.token);
        setExpiresAt(parsed.expires_at);
      } else {
        window.localStorage.removeItem(storageKey);
      }
    } catch {
      window.localStorage.removeItem(storageKey);
    }
  }, []);

  useEffect(() => {
    if (!loggedIn) {
      return;
    }

    refreshAllAdminData();
    const timer = window.setInterval(refreshAllAdminData, 15000);
    return () => window.clearInterval(timer);
  }, [loggedIn]);

  const authHeaders = {
    Authorization: `Bearer ${token}`,
  };

  const clearSession = () => {
    setToken("");
    setExpiresAt("");
    setAlerts([]);
    setInspection(null);
    setModeState(null);
    setRequestedMode("auto");
    window.localStorage.removeItem(storageKey);
  };

  const handleAuthFailure = () => {
    clearSession();
    setError("Session expired. Please log in again.");
  };

  const login = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");

    try {
      const response = await fetch(`${apiBase}/api/v1/admin/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ password }),
      });

      if (!response.ok) {
        if (response.status === 401) {
          setError("Invalid admin password");
        } else {
          setError(`Login failed (HTTP ${response.status})`);
        }
        return;
      }

      const payload = await response.json();
      setToken(payload.access_token);
      setExpiresAt(payload.expires_at);
      window.localStorage.setItem(
        storageKey,
        JSON.stringify({ token: payload.access_token, expires_at: payload.expires_at })
      );
      setPassword("");
    } catch {
      setError("Network error while logging in (check backend/CORS)");
    } finally {
      setBusy(false);
    }
  };

  async function refreshAlerts() {
    if (!token) {
      return;
    }

    try {
      const response = await fetch(`${apiBase}/api/v1/admin/alerts?limit=8`, {
        headers: authHeaders,
      });

      if (response.status === 401) {
        handleAuthFailure();
        return;
      }

      if (!response.ok) {
        throw new Error("Failed to load alerts");
      }

      const payload = await response.json();
      setAlerts(payload);
    } catch {
      setError("Unable to fetch alert events");
    }
  }

  async function refreshInspection() {
    if (!token) {
      return;
    }

    try {
      const response = await fetch(`${apiBase}/api/v1/admin/security/inspection`, {
        headers: authHeaders,
      });

      if (response.status === 401) {
        handleAuthFailure();
        return;
      }

      if (!response.ok) {
        throw new Error("Failed to load security inspection");
      }

      const payload = await response.json();
      setInspection(payload);
    } catch {
      setError("Unable to fetch security inspection");
    }
  }

  async function refreshPerceptionMode() {
    if (!token) {
      return;
    }

    try {
      const response = await fetch(`${apiBase}/api/v1/admin/perception-mode`, {
        headers: authHeaders,
      });

      if (response.status === 401) {
        handleAuthFailure();
        return;
      }

      if (!response.ok) {
        throw new Error("Failed to load perception mode");
      }

      const payload = await response.json();
      setModeState(payload);
      if (typeof payload.requested_mode === "string") {
        setRequestedMode(payload.requested_mode);
      }
    } catch {
      setError("Unable to fetch perception mode state");
    }
  }

  async function refreshAllAdminData() {
    await Promise.all([refreshAlerts(), refreshInspection(), refreshPerceptionMode()]);
  }

  async function exportCsv() {
    if (!token) {
      return;
    }

    setBusy(true);
    setError("");

    try {
      const response = await fetch(`${apiBase}/api/v1/admin/export.csv?limit=5000`, {
        headers: authHeaders,
      });

      if (response.status === 401) {
        handleAuthFailure();
        return;
      }

      if (!response.ok) {
        throw new Error("Export failed");
      }

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `realityos-export-${Date.now()}.csv`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch {
      setError("CSV export failed");
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    if (!token) {
      clearSession();
      return;
    }

    setBusy(true);
    setError("");
    try {
      await fetch(`${apiBase}/api/v1/admin/logout`, {
        method: "POST",
        headers: authHeaders,
      });
    } catch {
      // clear local session even if network logout call fails
    } finally {
      clearSession();
      setBusy(false);
    }
  }

  async function applyPerceptionMode(modeOverride) {
    if (!token) {
      return;
    }

    const modeToApply = typeof modeOverride === "string" ? modeOverride : requestedMode;

    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${apiBase}/api/v1/admin/perception-mode`, {
        method: "POST",
        headers: {
          ...authHeaders,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ mode: modeToApply }),
      });

      if (response.status === 401) {
        handleAuthFailure();
        return;
      }

      if (!response.ok) {
        setError(`Failed to apply mode (HTTP ${response.status})`);
        return;
      }

      const payload = await response.json();
      setModeState(payload);
      setRequestedMode(payload.requested_mode || modeToApply);
    } catch {
      setError("Perception mode update failed");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    const handleAdminCommand = async (event) => {
      const detail = event?.detail || {};
      const type = detail.type;
      const mode = detail.mode;

      if (!type) {
        return;
      }

      if (!token) {
        setError("Admin login required for voice admin commands");
        return;
      }

      setCommandInfo(`Voice command: ${type}${mode ? ` (${mode})` : ""}`);

      if (type === "refresh") {
        await refreshAllAdminData();
        return;
      }

      if (type === "export") {
        await exportCsv();
        return;
      }

      if (type === "logout") {
        await logout();
        return;
      }

      if (type === "set_mode") {
        if (typeof mode === "string") {
          setRequestedMode(mode);
          await applyPerceptionMode(mode);
        }
      }
    };

    window.addEventListener("realityos-admin-command", handleAdminCommand);
    return () => window.removeEventListener("realityos-admin-command", handleAdminCommand);
  }, [token, requestedMode]);

  if (!loggedIn) {
    return (
      <form className="grid gap-2" onSubmit={login}>
        <input
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          placeholder="Admin password"
          className="rounded-lg border border-white/15 bg-canvas px-3 py-2 text-sm text-white outline-none focus:border-accent"
        />
        <button
          type="submit"
          className="rounded-lg bg-accent/80 px-3 py-2 text-sm font-semibold text-canvas transition hover:bg-accent disabled:opacity-70"
          disabled={busy || password.length < 4}
        >
          {busy ? "Signing in..." : "Admin Login"}
        </button>
        {error ? <p className="text-xs text-danger">{error}</p> : null}
      </form>
    );
  }

  return (
    <div className="grid gap-3">
      <p className="text-xs font-mono text-muted">
        Authenticated until <span className="text-white">{expirationLabel}</span>
      </p>

      <div className="grid grid-cols-3 gap-2">
        <button
          type="button"
          className="rounded-lg bg-white/10 px-2 py-2 text-xs text-white transition hover:bg-white/20"
          onClick={refreshAllAdminData}
        >
          Refresh
        </button>
        <button
          type="button"
          className="rounded-lg bg-accent/80 px-2 py-2 text-xs font-semibold text-canvas transition hover:bg-accent disabled:opacity-70"
          onClick={exportCsv}
          disabled={busy}
        >
          Export CSV
        </button>
        <button
          type="button"
          className="rounded-lg bg-danger/80 px-2 py-2 text-xs font-semibold text-white transition hover:bg-danger"
          onClick={logout}
          disabled={busy}
        >
          Logout
        </button>
      </div>

      {error ? <p className="text-xs text-danger">{error}</p> : null}
      {commandInfo ? <p className="text-[11px] text-muted">{commandInfo}</p> : null}

      {inspection ? (
        <div className="rounded-lg border border-white/10 bg-canvas/70 p-2">
          <p className="text-[11px] font-mono uppercase tracking-[0.2em] text-muted">Security Posture</p>
          <p className={`text-xs font-semibold ${postureTone}`}>
            {inspection.overall_status?.toUpperCase()} | keys: {inspection.signing_key_count} | kid: {inspection.active_signing_kid}
          </p>
          <p className="text-[11px] text-muted">
            Mode: {inspection.perception_mode} | DB: {inspection.database_backend}
          </p>
          <p className="text-[11px] text-muted">
            Rate limit: {inspection.rate_limit_backend} | Token revocation: {inspection.token_blocklist_backend}
          </p>
        </div>
      ) : null}

      <div className="rounded-lg border border-white/10 bg-canvas/70 p-2">
        <p className="text-[11px] font-mono uppercase tracking-[0.2em] text-muted">Perception Mode</p>
        <p className="text-[11px] text-muted">
          Runtime: <span className="text-white">{modeState?.runtime_mode || "--"}</span> | Source:{" "}
          <span className="text-white">{modeState?.source || "--"}</span>
        </p>
        <div className="mt-2 grid grid-cols-[1fr_auto] gap-2">
          <select
            value={requestedMode}
            onChange={(event) => setRequestedMode(event.target.value)}
            className="rounded-lg border border-white/15 bg-canvas px-2 py-2 text-xs text-white outline-none focus:border-accent"
          >
            <option value="auto">Auto</option>
            <option value="simulation">Simulation</option>
            <option value="live">Live Camera</option>
          </select>
          <button
            type="button"
            className="rounded-lg bg-white/10 px-3 py-2 text-xs text-white transition hover:bg-white/20 disabled:opacity-70"
            onClick={applyPerceptionMode}
            disabled={busy}
          >
            Apply
          </button>
        </div>
      </div>

      <div className="max-h-56 space-y-2 overflow-y-auto">
        {alerts.length === 0 ? <p className="text-xs text-muted">No alert events recorded yet.</p> : null}
        {alerts.map((event) => (
          <article key={event.id} className="rounded-lg border border-danger/30 bg-danger/10 p-2">
            <p className="text-xs font-mono text-danger">
              {new Date(event.timestamp).toLocaleTimeString()} | Risk {Math.round(event.risk_probability * 100)}%
            </p>
            <p className="mt-1 text-xs text-white/90">{event.decision}</p>
            <p className="mt-1 text-[11px] text-muted">
              Webhook: {event.webhook_sent ? "sent" : event.webhook_status}
            </p>
          </article>
        ))}
      </div>
    </div>
  );
}

export default AdminPanel;
