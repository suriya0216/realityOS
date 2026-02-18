import { useEffect, useMemo, useState } from "react";

function VideoFeed({ apiBase }) {
  const [tick, setTick] = useState(0);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setTick((current) => current + 1);
    }, 1000);

    return () => window.clearInterval(timer);
  }, []);

  const src = useMemo(() => `${apiBase}/api/v1/video/frame?tick=${tick}`, [apiBase, tick]);

  return (
    <section className="rounded-2xl border border-white/10 bg-panel p-4 shadow-glass">
      <h3 className="mb-3 text-sm uppercase tracking-[0.2em] text-muted">Live Video Feed</h3>
      <div className="relative overflow-hidden rounded-xl border border-white/10 bg-canvas">
        {!failed ? (
          <img
            src={src}
            alt="Live feed"
            className="h-[320px] w-full object-cover sm:h-[420px]"
            onError={() => setFailed(true)}
            onLoad={() => setFailed(false)}
          />
        ) : (
          <div className="flex h-[320px] items-center justify-center bg-canvas text-sm text-muted sm:h-[420px]">
            Waiting for camera frame...
          </div>
        )}
      </div>
    </section>
  );
}

export default VideoFeed;

