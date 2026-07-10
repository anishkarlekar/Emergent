import React, { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";

/* REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH */

export default function AuthCallback() {
  const nav = useNavigate();
  const { refresh } = useAuth();
  const done = useRef(false);

  useEffect(() => {
    if (done.current) return;
    done.current = true;

    const hash = window.location.hash || "";
    const params = new URLSearchParams(hash.replace(/^#/, ""));
    const sessionId = params.get("session_id");
    if (!sessionId) {
      nav("/", { replace: true });
      return;
    }
    (async () => {
      try {
        await api.post("/auth/session", { session_id: sessionId });
        await refresh();
      } catch (e) {
        // Fall through to landing on failure
        console.error("session exchange failed", e);
      } finally {
        // Strip fragment and route to dashboard.
        window.history.replaceState({}, "", "/dashboard");
        nav("/dashboard", { replace: true });
      }
    })();
  }, [nav, refresh]);

  return (
    <div className="min-h-screen w-full flex items-center justify-center bg-white text-ink">
      <div className="text-center">
        <div className="font-display uppercase text-olive text-2xl tracking-[0.15em]">
          signing you in…
        </div>
        <div className="mt-2 font-mono text-xs text-olive/70 uppercase tracking-[0.2em]">
          one moment
        </div>
      </div>
    </div>
  );
}
