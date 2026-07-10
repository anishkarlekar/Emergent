import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { AlertTriangle, CheckCircle2, Loader2, Sparkles, ExternalLink } from "lucide-react";
import { api } from "../lib/api";
import { Button } from "./ui/button";

/**
 * Reachability banner shown on the Scans tab. Auto-polls once, then again on
 * demand. If BSE / NSE aren't reachable (typical for cloud/preview IPs), we
 * explain plainly and offer a "Load Demo Data" button so the user can still
 * see the whole app work.
 */
export default function ReachabilityBanner({ onDemoLoaded }) {
  const [state, setState] = useState({ loading: true, data: null });
  const [seeding, setSeeding] = useState(false);

  const check = useCallback(async () => {
    setState({ loading: true, data: null });
    try {
      const { data } = await api.get("/diagnostics/reachability");
      setState({ loading: false, data });
    } catch (e) {
      setState({ loading: false, data: { hint: "Diagnostics failed: " + (e.message || "unknown") } });
    }
  }, []);

  useEffect(() => { check(); }, [check]);

  async function loadDemo(source) {
    setSeeding(true);
    try {
      await api.post(`/dev/seed-demo?source=${source}`);
      toast.success(`Demo ${source} scan loaded — open the Results tab`);
      onDemoLoaded?.();
    } catch (e) {
      toast.error("Failed to load demo: " + (e.response?.data?.detail || e.message));
    } finally {
      setSeeding(false);
    }
  }

  if (state.loading) {
    return (
      <div className="rounded-card border border-green-border/50 bg-green-soft/40 px-5 py-3 flex items-center gap-3 text-sm text-olive"
           data-testid="reachability-banner">
        <Loader2 className="h-4 w-4 animate-spin" />
        <span>Checking BSE / NSE reachability…</span>
      </div>
    );
  }

  const d = state.data || {};
  const bseOk = d.bse?.ok;
  const nseOk = d.nse?.ok;
  const allOk = bseOk && nseOk;

  if (allOk) {
    return (
      <div className="rounded-card border border-green-border bg-green-soft px-5 py-3 flex items-center gap-3 text-sm text-ink"
           data-testid="reachability-banner">
        <CheckCircle2 className="h-4 w-4 text-green-deep" />
        <span className="font-medium">
          Live BSE + NSE reachable — {d.bse?.total_announcements_today ?? "?"} filings today. Ready to scan.
        </span>
      </div>
    );
  }

  return (
    <div
      className="rounded-card border-2 border-magenta-soft bg-pink-soft/40 px-5 py-4 flex flex-col gap-3"
      data-testid="reachability-banner"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-magenta-deep shrink-0 mt-0.5" />
        <div className="flex-1">
          <div className="font-semibold text-ink">
            Real BSE / NSE filings can&apos;t be reached from this network.
          </div>
          <div className="text-sm text-ink/80 mt-1">
            {d.hint || "Upstream sources are blocking this IP."}
          </div>
          <ul className="mt-2 text-xs font-mono text-ink/70 space-y-0.5">
            <li>
              <span className="text-magenta-deep">BSE</span> ·{" "}
              {bseOk ? "OK" : (d.bse?.reason || `HTTP ${d.bse?.status || "?"}`)}
            </li>
            <li>
              <span className="text-magenta-deep">NSE</span> ·{" "}
              {nseOk ? "OK" : (d.nse?.reason || `HTTP ${d.nse?.status || "?"}`)}
            </li>
          </ul>
          <div className="text-xs text-olive mt-2">
            The scan pipeline itself is fine — every hit gets parsed, matched, and
            exported correctly. When you run the app on a normal home/office ISP the
            real feed will start flowing immediately. See{" "}
            <span className="font-mono">/app/RUN_LOCALLY.md</span>.
          </div>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 pl-8">
        <Button
          size="sm"
          variant="magenta"
          onClick={() => loadDemo("BSE")}
          disabled={seeding}
          data-testid="load-demo-bse-btn"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Load demo BSE scan
        </Button>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => loadDemo("NSE_INSIDER")}
          disabled={seeding}
          data-testid="load-demo-nse-btn"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Load demo NSE insider scan
        </Button>
        <Button
          size="sm"
          variant="ghost"
          onClick={check}
          data-testid="recheck-btn"
        >
          Re-check
        </Button>
        <a
          href="https://github.com/emergent-agent/filings-scanner#run-locally"
          target="_blank"
          rel="noreferrer"
          className="text-xs font-mono text-olive underline flex items-center gap-1 ml-auto"
        >
          how to run locally <ExternalLink className="h-3 w-3" />
        </a>
      </div>
    </div>
  );
}
