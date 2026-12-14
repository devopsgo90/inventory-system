import { useEffect, useState } from "react";
import { APP_NAME } from "./lib/constants";

type HealthState = "checking" | "ok" | "down";

async function checkHealth(): Promise<HealthState> {
  try {
    const res = await fetch("/api/v1/health", { headers: { Accept: "application/json" } });
    return res.ok ? "ok" : "down";
  } catch {
    return "down";
  }
}

export default function App() {
  const [health, setHealth] = useState<HealthState>("checking");

  useEffect(() => {
    void checkHealth().then(setHealth);
  }, []);

  return (
    <main className="placeholder">
      <h1>{APP_NAME}</h1>
      <p>
        Fondasi terpasang. Status API:{" "}
        <strong data-testid="health">{health === "ok" ? "SEHAT" : health.toUpperCase()}</strong>
      </p>
      <p className="hint">
        Modul (auth, master data, stok, dashboard) menyusul sesuai TASKS.md.
      </p>
    </main>
  );
}
