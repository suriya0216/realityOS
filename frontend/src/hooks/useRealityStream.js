import { useEffect, useMemo, useRef, useState } from "react";

const defaultWs = import.meta.env.VITE_WS_URL || "ws://localhost:8000/ws/live";

const pick = (object, path) => {
  const chunks = path.split(".");
  let result = object;
  for (const key of chunks) {
    result = result?.[key];
  }
  return result;
};

export function useRealityStream() {
  const [status, setStatus] = useState("connecting");
  const [snapshot, setSnapshot] = useState(null);
  const [history, setHistory] = useState([]);
  const retryRef = useRef(null);

  useEffect(() => {
    let socket;
    let alive = true;

    const connect = () => {
      socket = new WebSocket(defaultWs);
      setStatus("connecting");

      socket.onopen = () => {
        setStatus("live");
      };

      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload.type === "heartbeat") {
            return;
          }

          setSnapshot(payload);
          setHistory((previous) => {
            const next = [...previous, payload];
            return next.length > 300 ? next.slice(next.length - 300) : next;
          });
        } catch {
          setStatus("desynced");
        }
      };

      socket.onerror = () => {
        setStatus("degraded");
      };

      socket.onclose = () => {
        if (!alive) {
          return;
        }
        setStatus("reconnecting");
        retryRef.current = window.setTimeout(connect, 2000);
      };
    };

    connect();

    return () => {
      alive = false;
      if (retryRef.current) {
        window.clearTimeout(retryRef.current);
      }
      if (socket) {
        socket.close();
      }
    };
  }, []);

  const chartData = useMemo(() => {
    return history.map((point, index) => ({
      x: index,
      engagement: pick(point, "behavior.engagement_score"),
      risk: pick(point, "prediction.risk_probability"),
      people: pick(point, "perception.people_count"),
      predicted: pick(point, "prediction.predicted_people"),
    }));
  }, [history]);

  return {
    status,
    snapshot,
    history: chartData,
  };
}

