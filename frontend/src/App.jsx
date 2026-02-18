import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Activity, AlertTriangle, Gauge, Radar, Shield, Users } from "lucide-react";
import AccessPortal from "./components/AccessPortal";
import DecisionPanel from "./components/DecisionPanel";
import ExplanationPanel from "./components/ExplanationPanel";
import PortfolioShowcase from "./components/PortfolioShowcase";
import RiskGauge from "./components/RiskGauge";
import RuntimeFeaturePanel from "./components/RuntimeFeaturePanel";
import StatCard from "./components/StatCard";
import VideoFeed from "./components/VideoFeed";
import VoiceControlPanel from "./components/VoiceControlPanel";
import { useRealityStream } from "./hooks/useRealityStream";

const apiBase = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const TrendChart = lazy(() => import("./components/TrendChart"));
const AdminPanel = lazy(() => import("./components/AdminPanel"));

const ACCESS_SESSION_KEY = "realityos_access_session_v1";
const ADMIN_SESSION_KEY = "realityos_admin_session";

function readAccessSession() {
  try {
    const raw = window.localStorage.getItem(ACCESS_SESSION_KEY);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw);
    if (!parsed?.access_token || !parsed?.expires_at || !parsed?.name || !parsed?.email) {
      return null;
    }
    if (new Date(parsed.expires_at) <= new Date()) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function writeAccessSession(session) {
  window.localStorage.setItem(ACCESS_SESSION_KEY, JSON.stringify(session));
}

function clearAccessSession() {
  window.localStorage.removeItem(ACCESS_SESSION_KEY);
}

function hasActiveAdminSession() {
  try {
    const raw = window.localStorage.getItem(ADMIN_SESSION_KEY);
    if (!raw) {
      return false;
    }
    const parsed = JSON.parse(raw);
    if (!parsed?.token || !parsed?.expires_at) {
      return false;
    }
    return new Date(parsed.expires_at) > new Date();
  } catch {
    return false;
  }
}

function PanelSkeleton({ label = "Loading module...", heightClass = "h-[220px]" }) {
  return (
    <section className="rounded-2xl border border-white/10 bg-panel p-4 shadow-glass">
      <div className={`animate-pulse rounded-lg bg-white/5 ${heightClass}`} />
      <p className="mt-3 text-xs font-mono uppercase tracking-[0.18em] text-muted">{label}</p>
    </section>
  );
}

function ControlDeck({ session, onProjectLogout }) {
  const { status, snapshot, history } = useRealityStream();

  const [voiceSupported, setVoiceSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [autoNarration, setAutoNarration] = useState(true);
  const [lastVoiceCommand, setLastVoiceCommand] = useState("");
  const [voiceStatus, setVoiceStatus] = useState("Voice system ready.");

  const recognitionRef = useRef(null);
  const keepListeningRef = useRef(false);
  const lastNarrationKeyRef = useRef("");
  const lastNarrationAtRef = useRef(0);

  const densityTone = useMemo(() => {
    const density = snapshot?.perception?.density_level || "LOW";
    if (density === "HIGH") return "text-danger";
    if (density === "MEDIUM") return "text-warning";
    return "text-accent";
  }, [snapshot]);

  const runtimeFeature = snapshot?.runtime_feature;

  const decisionNarration = useMemo(() => {
    if (!snapshot) {
      return "";
    }
    const decision = snapshot.decision?.decision || "No decision available yet.";
    const confidence = Math.round((snapshot.decision?.confidence || 0) * 100);
    const people = snapshot.perception?.people_count ?? 0;
    const density = snapshot.perception?.density_level || "LOW";
    const risk = Math.round((snapshot.prediction?.risk_probability || 0) * 100);
    return `Decision update. ${decision}. Confidence ${confidence} percent. Crowd ${people}, density ${density}, risk ${risk} percent.`;
  }, [snapshot]);

  const runtimeNarration = useMemo(() => {
    if (!runtimeFeature) {
      return "";
    }
    const systemType = runtimeFeature.system_type || "unknown";
    const trend = runtimeFeature.trend_direction || "stable";
    const people5m = runtimeFeature.predicted_people_5m ?? 0;
    const risk5m = Math.round((runtimeFeature.predicted_risk_5m || 0) * 100);
    const confidence = Math.round((runtimeFeature.confidence || 0) * 100);
    return `Runtime feature report. System type ${systemType}. Trend ${trend}. Five minute people forecast ${people5m}. Five minute risk ${risk5m} percent. Confidence ${confidence} percent.`;
  }, [runtimeFeature]);

  const voiceFacts = useMemo(() => {
    if (!snapshot) {
      return { status: "", crowd: "", engagement: "", risk: "", prediction: "" };
    }

    const people = snapshot.perception?.people_count ?? 0;
    const density = snapshot.perception?.density_level || "LOW";
    const motion = Math.round((snapshot.perception?.motion_intensity ?? 0) * 100);

    const engagement = Math.round((snapshot.behavior?.engagement_score ?? 0) * 100);
    const stability = Math.round((snapshot.behavior?.crowd_stability_score ?? 0) * 100);
    const drop = snapshot.behavior?.engagement_drop ? "yes" : "no";
    const spike = snapshot.behavior?.abnormal_spike ? "yes" : "no";

    const riskProb = Math.round((snapshot.prediction?.risk_probability ?? 0) * 100);
    const riskIndex = Math.round((snapshot.behavior?.risk_index ?? 0) * 100);
    const alert = snapshot.decision?.alert ? "active" : "clear";

    const predictedPeople = snapshot.prediction?.predicted_people ?? 0;
    const predictedEngagement = snapshot.prediction?.predicted_engagement || "UNKNOWN";

    return {
      status:
        `Status report. People ${people}, density ${density}, motion ${motion} percent. ` +
        `Engagement ${engagement} percent, stability ${stability} percent. ` +
        `Risk probability ${riskProb} percent, alert ${alert}. ` +
        `Prediction: ${predictedPeople} people in two minutes, engagement ${predictedEngagement}. ` +
        `Flags: engagement drop ${drop}, abnormal spike ${spike}.`,
      crowd: `Crowd update. People ${people}. Density ${density}. Motion ${motion} percent.`,
      engagement: `Engagement update. Engagement ${engagement} percent. Stability ${stability} percent. Engagement drop ${drop}.`,
      risk: `Risk update. Risk probability ${riskProb} percent. Risk index ${riskIndex} percent. Alert ${alert}.`,
      prediction: `Prediction update. In two minutes: ${predictedPeople} people, engagement ${predictedEngagement}. Risk probability ${riskProb} percent.`,
    };
  }, [snapshot]);

  const speakText = useCallback(
    (text) => {
      if (!voiceEnabled || !text || !("speechSynthesis" in window)) {
        return false;
      }
      try {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.rate = 1;
        utterance.pitch = 1;
        utterance.volume = 1;
        window.speechSynthesis.speak(utterance);
        return true;
      } catch {
        return false;
      }
    },
    [voiceEnabled]
  );

  const stopSpeaking = useCallback(() => {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setVoiceStatus("Speech stopped.");
  }, []);

  const dispatchAdminCommand = useCallback((type, payload = {}) => {
    window.dispatchEvent(new CustomEvent("realityos-admin-command", { detail: { type, ...payload } }));
  }, []);

  const requireAdminSession = useCallback(() => {
    if (hasActiveAdminSession()) {
      return true;
    }
    const message = "Admin login required in Admin Console before this command.";
    setVoiceStatus(message);
    speakText(message);
    return false;
  }, [speakText]);

  const handleVoiceCommand = useCallback(
    (commandText) => {
      const normalized = commandText.trim().toLowerCase();
      if (!normalized) {
        return;
      }

      setLastVoiceCommand(normalized);

      if (normalized.includes("help") || normalized.includes("commands")) {
        const message =
          "Available commands: read status, read crowd, read engagement, read risk, read prediction, read decision, read runtime feature, refresh admin, export CSV, mode live, mode simulation, mode auto, logout admin.";
        setVoiceStatus(message);
        speakText(message);
        return;
      }

      if (normalized.includes("read runtime") || normalized.includes("read system type") || normalized.includes("runtime feature")) {
        if (!runtimeNarration) {
          setVoiceStatus("Runtime feature not ready yet.");
          return;
        }
        speakText(runtimeNarration);
        setVoiceStatus("Runtime feature narration sent.");
        return;
      }

      if (normalized.includes("read status") || normalized.includes("read overview") || normalized.includes("read snapshot")) {
        if (!voiceFacts.status) {
          setVoiceStatus("Status not ready yet.");
          return;
        }
        speakText(voiceFacts.status);
        setVoiceStatus("Status narration sent.");
        return;
      }

      if (normalized.includes("read crowd")) {
        if (!voiceFacts.crowd) {
          setVoiceStatus("Crowd telemetry not ready yet.");
          return;
        }
        speakText(voiceFacts.crowd);
        setVoiceStatus("Crowd narration sent.");
        return;
      }

      if (normalized.includes("read engagement")) {
        if (!voiceFacts.engagement) {
          setVoiceStatus("Engagement telemetry not ready yet.");
          return;
        }
        speakText(voiceFacts.engagement);
        setVoiceStatus("Engagement narration sent.");
        return;
      }

      if (normalized.includes("read risk")) {
        if (!voiceFacts.risk) {
          setVoiceStatus("Risk telemetry not ready yet.");
          return;
        }
        speakText(voiceFacts.risk);
        setVoiceStatus("Risk narration sent.");
        return;
      }

      if (normalized.includes("read prediction") || normalized.includes("read forecast")) {
        if (!voiceFacts.prediction) {
          setVoiceStatus("Prediction not ready yet.");
          return;
        }
        speakText(voiceFacts.prediction);
        setVoiceStatus("Prediction narration sent.");
        return;
      }

      if (normalized.includes("read decision") || normalized.includes("speak decision") || normalized.includes("read explanation")) {
        if (!decisionNarration) {
          setVoiceStatus("Decision not ready yet.");
          return;
        }
        speakText(decisionNarration);
        setVoiceStatus("Decision narration sent.");
        return;
      }

      if (normalized.includes("stop speech")) {
        stopSpeaking();
        return;
      }

      if (normalized.includes("mute voice") || normalized.includes("mute narration")) {
        setVoiceEnabled(false);
        stopSpeaking();
        setVoiceStatus("Voice output muted.");
        return;
      }

      if (normalized.includes("unmute voice") || normalized.includes("enable voice")) {
        setVoiceEnabled(true);
        setVoiceStatus("Voice output enabled.");
        window.setTimeout(() => {
          if ("speechSynthesis" in window) {
            window.speechSynthesis.cancel();
            window.speechSynthesis.speak(new SpeechSynthesisUtterance("Voice output enabled."));
          }
        }, 60);
        return;
      }

      if (normalized.includes("logout project") || normalized.includes("log out project")) {
        setVoiceStatus("Logging out from project access.");
        speakText("Logging out from project access.");
        onProjectLogout();
        return;
      }

      if (normalized.includes("refresh admin")) {
        if (!requireAdminSession()) return;
        dispatchAdminCommand("refresh");
        setVoiceStatus("Admin refresh requested.");
        speakText("Admin data refresh requested.");
        return;
      }

      if (normalized.includes("export csv") || normalized.includes("export data")) {
        if (!requireAdminSession()) return;
        dispatchAdminCommand("export");
        setVoiceStatus("CSV export requested.");
        speakText("CSV export requested.");
        return;
      }

      if (normalized.includes("logout admin") || normalized.includes("log out admin")) {
        if (!requireAdminSession()) return;
        dispatchAdminCommand("logout");
        setVoiceStatus("Admin logout requested.");
        speakText("Admin logout requested.");
        return;
      }

      if (normalized.includes("mode live")) {
        if (!requireAdminSession()) return;
        dispatchAdminCommand("set_mode", { mode: "live" });
        setVoiceStatus("Perception mode switching to live camera.");
        speakText("Switching perception mode to live camera.");
        return;
      }

      if (normalized.includes("mode simulation")) {
        if (!requireAdminSession()) return;
        dispatchAdminCommand("set_mode", { mode: "simulation" });
        setVoiceStatus("Perception mode switching to simulation.");
        speakText("Switching perception mode to simulation.");
        return;
      }

      if (normalized.includes("mode auto")) {
        if (!requireAdminSession()) return;
        dispatchAdminCommand("set_mode", { mode: "auto" });
        setVoiceStatus("Perception mode switching to auto.");
        speakText("Switching perception mode to auto.");
        return;
      }

      setVoiceStatus("Command not recognized. Say 'help commands' for available actions.");
    },
    [decisionNarration, dispatchAdminCommand, onProjectLogout, requireAdminSession, runtimeNarration, speakText, stopSpeaking, voiceFacts]
  );

  useEffect(() => {
    const RecognitionApi = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!RecognitionApi) {
      setVoiceSupported(false);
      setVoiceStatus("Speech recognition unavailable in this browser.");
      return;
    }

    setVoiceSupported(true);
    const recognition = new RecognitionApi();
    recognition.lang = "en-US";
    recognition.continuous = true;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onresult = (event) => {
      const transcript = event.results?.[event.resultIndex]?.[0]?.transcript || "";
      handleVoiceCommand(transcript);
    };

    recognition.onerror = (event) => {
      setVoiceStatus(`Voice error: ${event.error}`);
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        keepListeningRef.current = false;
        setListening(false);
      }
    };

    recognition.onend = () => {
      if (!keepListeningRef.current) {
        setListening(false);
        return;
      }
      try {
        recognition.start();
      } catch {
        setListening(false);
      }
    };

    recognitionRef.current = recognition;

    return () => {
      keepListeningRef.current = false;
      try {
        recognition.onend = null;
        recognition.stop();
      } catch {
        // ignore stop failures
      }
      recognitionRef.current = null;
    };
  }, [handleVoiceCommand]);

  const startListening = useCallback(() => {
    if (!voiceSupported || !recognitionRef.current) {
      setVoiceStatus("Speech recognition unavailable.");
      return;
    }
    keepListeningRef.current = true;
    try {
      recognitionRef.current.start();
      setListening(true);
      setVoiceStatus("Voice control listening.");
    } catch {
      setVoiceStatus("Microphone is busy or not allowed.");
    }
  }, [voiceSupported]);

  const stopListening = useCallback(() => {
    keepListeningRef.current = false;
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore stop failures
      }
    }
    setListening(false);
    setVoiceStatus("Voice control paused.");
  }, []);

  const readDecisionNow = useCallback(() => {
    if (!decisionNarration) {
      setVoiceStatus("Decision not ready yet.");
      return;
    }
    const spoken = speakText(decisionNarration);
    setVoiceStatus(spoken ? "Decision spoken." : "Voice output is muted.");
  }, [decisionNarration, speakText]);

  const toggleVoice = useCallback(() => {
    setVoiceEnabled((current) => {
      const next = !current;
      if (!next && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
      return next;
    });
  }, []);

  const toggleAutoNarration = useCallback(() => {
    setAutoNarration((current) => !current);
  }, []);

  useEffect(() => {
    if (!autoNarration || !voiceEnabled || !snapshot || !decisionNarration) {
      return;
    }

    const key = `${snapshot.decision?.decision || ""}|${snapshot.decision?.alert ? "1" : "0"}|${
      snapshot.prediction?.predicted_engagement || ""
    }`;
    const now = Date.now();
    if (!key || key === lastNarrationKeyRef.current) {
      return;
    }
    if (now - lastNarrationAtRef.current < 9000) {
      return;
    }

    const spoken = speakText(decisionNarration);
    if (spoken) {
      lastNarrationKeyRef.current = key;
      lastNarrationAtRef.current = now;
      setVoiceStatus("Auto narration delivered.");
    }
  }, [autoNarration, decisionNarration, snapshot, speakText, voiceEnabled]);

  return (
    <main className="mx-auto min-h-screen max-w-[1600px] p-4 sm:p-8">
      <PortfolioShowcase session={session} status={status} snapshot={snapshot} onProjectLogout={onProjectLogout} />

      <section className="mt-4 rounded-2xl border border-white/10 bg-panel/70 p-4 shadow-glass">
        <p className="mb-3 text-sm font-mono uppercase tracking-[0.2em] text-muted">Live KPI Layer</p>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard icon={Users} label="People Count" value={snapshot?.perception?.people_count ?? "--"} />
          <StatCard icon={Radar} label="Density Level" value={snapshot?.perception?.density_level ?? "--"} valueClass={densityTone} />
          <StatCard
            icon={Activity}
            label="Engagement Score"
            value={snapshot ? `${Math.round(snapshot.behavior.engagement_score * 100)}%` : "--"}
          />
          <StatCard
            icon={AlertTriangle}
            label="Risk Probability"
            value={snapshot ? `${Math.round(snapshot.prediction.risk_probability * 100)}%` : "--"}
            valueClass={snapshot?.prediction?.risk_probability > 0.65 ? "text-danger" : "text-accent"}
          />
        </div>
      </section>

      <section className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <div className="grid gap-4">
          <VideoFeed apiBase={apiBase} />
          <Suspense fallback={<PanelSkeleton label="Loading analytics..." />}>
            <TrendChart
              title="Engagement vs Risk"
              data={history}
              dataKeys={[
                { key: "engagement", label: "Engagement", stroke: "#34d6b3" },
                { key: "risk", label: "Risk", stroke: "#ff5c7a" },
              ]}
            />
          </Suspense>
          <Suspense fallback={<PanelSkeleton label="Loading crowd forecast..." />}>
            <TrendChart
              title="Crowd and Prediction"
              data={history}
              dataKeys={[
                { key: "people", label: "Current Crowd", stroke: "#8aa8ff" },
                { key: "predicted", label: "Predicted Crowd", stroke: "#f9a826" },
              ]}
            />
          </Suspense>
        </div>

        <div className="grid gap-4">
          <div className="rounded-2xl border border-white/10 bg-panel p-4 shadow-glass">
            <div className="mb-4 flex items-center gap-2 text-sm text-muted">
              <Gauge size={16} />
              Risk Gauge
            </div>
            <RiskGauge value={snapshot?.prediction?.risk_probability ?? 0} />
            <div className="mt-4 font-mono text-xs text-muted">
              Predicted Engagement: <span className="text-white">{snapshot?.prediction?.predicted_engagement ?? "--"}</span>
            </div>
          </div>

          <DecisionPanel decision={snapshot?.decision?.decision} confidence={snapshot?.decision?.confidence} alert={snapshot?.decision?.alert} />
          <RuntimeFeaturePanel runtimeFeature={runtimeFeature} />
          <ExplanationPanel explanation={snapshot?.explanation} />

          <VoiceControlPanel
            supported={voiceSupported}
            listening={listening}
            voiceEnabled={voiceEnabled}
            autoNarration={autoNarration}
            lastCommand={lastVoiceCommand}
            statusMessage={voiceStatus}
            onStartListening={startListening}
            onStopListening={stopListening}
            onToggleVoice={toggleVoice}
            onToggleAutoNarration={toggleAutoNarration}
            onReadDecision={readDecisionNow}
            onStopSpeaking={stopSpeaking}
          />

          <div className="rounded-2xl border border-white/10 bg-panel2 p-4 shadow-glass">
            <p className="mb-2 text-sm text-muted">System Flags</p>
            <div className="flex flex-wrap gap-2 text-xs font-mono">
              <span className={`rounded-full px-3 py-1 ${snapshot?.behavior?.engagement_drop ? "bg-warning/20 text-warning" : "bg-white/10 text-muted"}`}>
                Engagement Drop {snapshot?.behavior?.engagement_drop ? "YES" : "NO"}
              </span>
              <span className={`rounded-full px-3 py-1 ${snapshot?.behavior?.abnormal_spike ? "bg-danger/20 text-danger" : "bg-white/10 text-muted"}`}>
                Abnormal Spike {snapshot?.behavior?.abnormal_spike ? "YES" : "NO"}
              </span>
              <span className={`rounded-full px-3 py-1 ${snapshot?.decision?.alert ? "bg-danger/20 text-danger" : "bg-accent/20 text-accent"}`}>
                Alert {snapshot?.decision?.alert ? "ACTIVE" : "CLEAR"}
              </span>
            </div>
          </div>

          <div className="rounded-2xl border border-white/10 bg-panel p-4 shadow-glass">
            <div className="mb-3 flex items-center gap-2 text-sm text-muted">
              <Shield size={16} />
              Admin Console
            </div>
            <Suspense fallback={<PanelSkeleton label="Loading admin console..." heightClass="h-28" />}>
              <AdminPanel apiBase={apiBase} />
            </Suspense>
          </div>
        </div>
      </section>

      <footer className="mt-6 text-center font-mono text-[11px] uppercase tracking-[0.2em] text-muted/80">
        RealityOS | Perception | Prediction | Decision | Explainability | VoiceOps
      </footer>
    </main>
  );
}

function App() {
  const [session, setSession] = useState(() => readAccessSession());

  const onAuthenticated = useCallback((nextSession) => {
    setSession(nextSession);
    writeAccessSession(nextSession);
  }, []);

  const onProjectLogout = useCallback(async () => {
    const token = session?.access_token;
    if (token) {
      try {
        await fetch(`${apiBase}/api/v1/access/logout`, {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
        });
      } catch {
        // clear local session even if logout call fails
      }
    }
    clearAccessSession();
    setSession(null);
  }, [session]);

  if (!session) {
    return <AccessPortal apiBase={apiBase} onAuthenticated={onAuthenticated} />;
  }

  return <ControlDeck session={session} onProjectLogout={onProjectLogout} />;
}

export default App;
