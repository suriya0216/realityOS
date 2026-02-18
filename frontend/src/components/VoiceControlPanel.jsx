import { Mic, MicOff, Volume2, VolumeX, Waves } from "lucide-react";

function VoiceControlPanel({
  supported,
  listening,
  voiceEnabled,
  autoNarration,
  lastCommand,
  statusMessage,
  onStartListening,
  onStopListening,
  onToggleVoice,
  onToggleAutoNarration,
  onReadDecision,
  onStopSpeaking,
}) {
  return (
    <section className="rounded-2xl border border-white/10 bg-panel p-4 shadow-glass">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm uppercase tracking-[0.2em] text-muted">Voice Control</h3>
        <span
          className={`rounded-full px-3 py-1 text-xs font-mono ${
            listening ? "bg-accent/20 text-accent" : "bg-white/10 text-muted"
          }`}
        >
          {listening ? "LISTENING" : "IDLE"}
        </span>
      </div>

      {!supported ? (
        <p className="text-xs text-warning">Speech recognition is not supported in this browser.</p>
      ) : (
        <div className="grid gap-2">
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-accent/80 px-3 py-2 text-xs font-semibold text-canvas transition hover:bg-accent disabled:opacity-70"
              onClick={onStartListening}
              disabled={listening}
            >
              <Mic size={14} />
              Start Voice
            </button>
            <button
              type="button"
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-white/10 px-3 py-2 text-xs text-white transition hover:bg-white/20 disabled:opacity-70"
              onClick={onStopListening}
              disabled={!listening}
            >
              <MicOff size={14} />
              Stop Voice
            </button>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-white/10 px-3 py-2 text-xs text-white transition hover:bg-white/20"
              onClick={onReadDecision}
            >
              <Waves size={14} />
              Speak Decision
            </button>
            <button
              type="button"
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-white/10 px-3 py-2 text-xs text-white transition hover:bg-white/20"
              onClick={onStopSpeaking}
            >
              <MicOff size={14} />
              Stop Speech
            </button>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              className={`inline-flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                voiceEnabled ? "bg-accent/80 text-canvas hover:bg-accent" : "bg-white/10 text-white hover:bg-white/20"
              }`}
              onClick={onToggleVoice}
            >
              {voiceEnabled ? <Volume2 size={14} /> : <VolumeX size={14} />}
              {voiceEnabled ? "Voice ON" : "Voice OFF"}
            </button>
            <button
              type="button"
              className={`inline-flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                autoNarration ? "bg-accent/80 text-canvas hover:bg-accent" : "bg-white/10 text-white hover:bg-white/20"
              }`}
              onClick={onToggleAutoNarration}
            >
              <Waves size={14} />
              Auto Narration
            </button>
          </div>
        </div>
      )}

      <div className="mt-3 space-y-1">
        {statusMessage ? <p className="text-xs text-muted">{statusMessage}</p> : null}
        {lastCommand ? (
          <p className="text-xs font-mono text-accent">
            Last command: <span className="text-white/90">{lastCommand}</span>
          </p>
        ) : null}
      </div>

      <div className="mt-3 rounded-lg border border-white/10 bg-canvas/60 p-2">
        <p className="text-[11px] font-mono uppercase tracking-[0.15em] text-muted">Voice Commands</p>
        <p className="mt-1 text-[11px] text-white/80">
          "read status", "read crowd", "read engagement", "read risk", "read prediction", "read decision", "read runtime feature", "refresh admin",
          "export csv", "mode live", "mode simulation", "mode auto", "logout admin"
        </p>
      </div>
    </section>
  );
}

export default VoiceControlPanel;
