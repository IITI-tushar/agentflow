// Calls `load` now and then every 2 seconds, so the screen stays live.
import { useEffect, useState } from "react";

export function usePolling<T>(load: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const tick = () => load().then(setData).catch((e) => setError(String(e)));
    tick();
    const timer = setInterval(tick, 2000);
    return () => clearInterval(timer);
  }, deps);

  return { data, error };
}
