import React, { useEffect, useMemo, useState, useCallback } from "react";
import { toast } from "sonner";
import {
  Play,
  Square,
  Loader2,
  X,
  Plus,
} from "lucide-react";
import { api } from "../lib/api";
import { Card } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Badge } from "../components/ui/badge";
import { Checkbox } from "../components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "../components/ui/dialog";
import { cn } from "../lib/utils";
import Schedules from "./Schedules";

const SOURCES = [
  { id: "BSE", label: "BSE Company Filings" },
  { id: "NSE_INSIDER", label: "NSE Insider Trading Filings" },
];

function isoToday(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() - offsetDays);
  return d.toISOString().slice(0, 10);
}

function ProgressBar({ done, total, matches }) {
  const pct = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0;
  const filled = Math.round(pct / 5);
  const bar = "█".repeat(filled) + "░".repeat(20 - filled);
  return (
    <div className="font-mono text-xs text-zinc-300" data-testid="scan-progress-bar">
      <div className="flex items-center gap-3">
        <span className="text-emerald-400">[{bar}]</span>
        <span className="text-zinc-200">{pct}%</span>
        <span className="text-zinc-500">
          {done}/{total || "…"} filings · {matches} matches
        </span>
      </div>
    </div>
  );
}

export default function Scans({ onScanComplete }) {
  const [source, setSource] = useState("BSE");
  const [fromDate, setFromDate] = useState(isoToday(3));
  const [toDate, setToDate] = useState(isoToday(0));
  const [keywordSets, setKeywordSets] = useState([]);
  const [activeKsId, setActiveKsId] = useState(null);
  const [selectedKw, setSelectedKw] = useState(new Set());
  const [customKw, setCustomKw] = useState("");
  const [scanPdf, setScanPdf] = useState(true);
  const [watchlists, setWatchlists] = useState([]);
  const [selectedWls, setSelectedWls] = useState(new Set());
  const [runningScans, setRunningScans] = useState([]);
  const [scanHistory, setScanHistory] = useState([]);
  const [naming, setNaming] = useState(null); // { id, defaultName }
  const [nameValue, setNameValue] = useState("");
  const [creatingKs, setCreatingKs] = useState(false);
  const [newKsName, setNewKsName] = useState("");
  const [newKsKeywords, setNewKsKeywords] = useState("");

  const activeKs = useMemo(
    () => keywordSets.find((k) => k.id === activeKsId),
    [keywordSets, activeKsId],
  );

  const loadKeywordSets = useCallback(async () => {
    const { data } = await api.get("/keyword-sets");
    setKeywordSets(data);
    if (data.length && !activeKsId) {
      setActiveKsId(data[0].id);
      setSelectedKw(new Set(data[0].keywords));
    }
  }, [activeKsId]);

  const loadWatchlists = useCallback(async () => {
    const { data } = await api.get("/watchlists");
    setWatchlists(data);
  }, []);

  const loadScans = useCallback(async () => {
    const { data } = await api.get("/scans");
    setRunningScans(data.filter((s) => s.status === "running"));
    setScanHistory(data.filter((s) => s.status !== "running"));
  }, []);

  useEffect(() => {
    loadKeywordSets();
    loadWatchlists();
    loadScans();
  }, [loadKeywordSets, loadWatchlists, loadScans]);

  // Poll running scans every 1.2s
  useEffect(() => {
    if (runningScans.length === 0) return;
    const t = setInterval(async () => {
      const updated = await Promise.all(
        runningScans.map((s) => api.get(`/scans/${s.id}`).then((r) => r.data)),
      );
      const stillRunning = updated.filter((s) => s.status === "running");
      const justFinished = updated.filter((s) => s.status !== "running");
      setRunningScans(stillRunning);
      if (justFinished.length) {
        justFinished.forEach((s) => {
          if (s.status === "completed") {
            toast.success(
              `Scan finished · ${s.matches_count} matches / ${s.total_filings} filings`,
              { description: "Name it to save in Results." },
            );
            setNaming({ id: s.id, defaultName: buildDefaultName(s) });
            setNameValue(buildDefaultName(s));
          } else if (s.status === "cancelled") {
            toast(`Scan cancelled`);
          } else if (s.status === "error") {
            toast.error(`Scan error: ${s.error || "unknown"}`);
          }
        });
        loadScans();
        onScanComplete?.();
      }
    }, 1200);
    return () => clearInterval(t);
  }, [runningScans, loadScans, onScanComplete]);

  function buildDefaultName(scan) {
    const src = scan.source === "BSE" ? "BSE" : "NSE-Insider";
    const now = new Date();
    const dt = now
      .toISOString()
      .replace("T", " ")
      .replace(/\..*/, "")
      .slice(0, 16);
    return `${src} · ${scan.from_date} → ${scan.to_date} · ${dt}`;
  }

  function toggleKw(kw) {
    setSelectedKw((prev) => {
      const s = new Set(prev);
      if (s.has(kw)) s.delete(kw);
      else s.add(kw);
      return s;
    });
  }

  function toggleWatchlist(id) {
    setSelectedWls((prev) => {
      const s = new Set(prev);
      if (s.has(id)) s.delete(id);
      else s.add(id);
      return s;
    });
  }

  async function addCustomKeywordToActive() {
    const kw = customKw.trim();
    if (!kw || !activeKs) return;
    if (activeKs.keywords.includes(kw)) {
      toast("Keyword already exists");
      setCustomKw("");
      return;
    }
    const next = [...activeKs.keywords, kw];
    await api.put(`/keyword-sets/${activeKs.id}`, {
      name: activeKs.name,
      keywords: next,
    });
    setCustomKw("");
    await loadKeywordSets();
    setSelectedKw((prev) => new Set([...prev, kw]));
  }

  async function removeKeywordFromActive(kw) {
    if (!activeKs) return;
    const next = activeKs.keywords.filter((k) => k !== kw);
    await api.put(`/keyword-sets/${activeKs.id}`, {
      name: activeKs.name,
      keywords: next,
    });
    await loadKeywordSets();
    setSelectedKw((prev) => {
      const s = new Set(prev);
      s.delete(kw);
      return s;
    });
  }

  async function createKeywordSet() {
    const kws = newKsKeywords
      .split(/[,\n]/)
      .map((s) => s.trim())
      .filter(Boolean);
    const { data } = await api.post("/keyword-sets", {
      name: newKsName.trim() || "Untitled set",
      keywords: kws,
    });
    setCreatingKs(false);
    setNewKsName("");
    setNewKsKeywords("");
    await loadKeywordSets();
    setActiveKsId(data.id);
    setSelectedKw(new Set(data.keywords));
    toast.success("Keyword set created");
  }

  async function startScan() {
    if (runningScans.length > 0) {
      toast.error("A scan is already running. Cancel it or wait for it to finish.");
      return;
    }
    const kws = Array.from(selectedKw);
    if (kws.length === 0) {
      toast.error("Select at least one keyword");
      return;
    }
    try {
      const { data } = await api.post("/scans", {
        source,
        from_date: fromDate,
        to_date: toDate,
        keywords: kws,
        scan_pdf_content: scanPdf,
        watchlist_ids: Array.from(selectedWls),
      });
      toast.success(`Scan started · ${source}`);
      setRunningScans((prev) => [...prev, data]);
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to start scan");
    }
  }

  async function cancelScan(id) {
    await api.post(`/scans/${id}/cancel`).catch(() => {});
    toast("Cancelling…");
  }

  async function saveScanName() {
    if (!naming) return;
    await api.post(`/scans/${naming.id}/name`, { name: nameValue.trim() || naming.defaultName });
    setNaming(null);
    await loadScans();
    onScanComplete?.();
    toast.success("Scan saved to Results");
  }

  return (
    <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_360px] gap-6">
      <div className="flex flex-col gap-6">
        <Card>
          <div className="flex items-center justify-between mb-4">
            <div>
              <div className="text-xs font-mono uppercase tracking-[0.15em] text-zinc-500">
                new scan
              </div>
              <div className="text-lg font-medium tracking-tight">
                Configure & Run
              </div>
            </div>
            <div className="flex items-center gap-2">
              {SOURCES.map((s) => (
                <button
                  key={s.id}
                  data-testid={`source-${s.id}`}
                  onClick={() => setSource(s.id)}
                  className={cn(
                    "h-9 px-3 rounded-sm border text-xs font-mono uppercase tracking-[0.1em] transition-colors duration-150",
                    source === s.id
                      ? "bg-white text-black border-white"
                      : "border-zinc-700 text-zinc-300 hover:bg-zinc-900 hover:text-white",
                  )}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                from date
              </span>
              <Input
                type="date"
                value={fromDate}
                onChange={(e) => setFromDate(e.target.value)}
                data-testid="scan-from-date"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                to date
              </span>
              <Input
                type="date"
                value={toDate}
                onChange={(e) => setToDate(e.target.value)}
                data-testid="scan-to-date"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                keyword set
              </span>
              <select
                className="h-9 rounded-sm border border-zinc-800 bg-zinc-950 px-2 text-sm text-white focus:outline-none focus:ring-1 focus:ring-zinc-400"
                value={activeKsId || ""}
                onChange={(e) => {
                  const id = e.target.value;
                  setActiveKsId(id);
                  const ks = keywordSets.find((k) => k.id === id);
                  setSelectedKw(new Set(ks?.keywords || []));
                }}
                data-testid="keyword-set-select"
              >
                {keywordSets.map((k) => (
                  <option key={k.id} value={k.id}>
                    {k.name} ({k.keywords.length})
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                deep pdf scan
              </span>
              <div className="h-9 flex items-center gap-2 border border-zinc-800 rounded-sm bg-zinc-950 px-3">
                <Checkbox
                  id="pdf-check"
                  checked={scanPdf}
                  onCheckedChange={(v) => setScanPdf(!!v)}
                  data-testid="scan-pdf-content"
                />
                <label htmlFor="pdf-check" className="text-xs text-zinc-300 cursor-pointer">
                  read attached PDFs in-memory
                </label>
              </div>
            </label>
          </div>

          <div className="border border-zinc-800 rounded-sm p-4 mb-6">
            <div className="flex items-center justify-between mb-3">
              <div className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                keywords in this set — click to toggle for this scan
              </div>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => setCreatingKs(true)}
                data-testid="new-keyword-set-btn"
              >
                <Plus className="h-3.5 w-3.5" /> new set
              </Button>
            </div>
            <div className="flex flex-wrap gap-1.5 mb-3" data-testid="keyword-chips">
              {(activeKs?.keywords || []).map((kw) => {
                const on = selectedKw.has(kw);
                return (
                  <span
                    key={kw}
                    className={cn(
                      "group inline-flex items-center gap-1 pl-2 pr-1 py-0.5 rounded-sm border font-mono text-xs cursor-pointer transition-colors duration-150",
                      on
                        ? "bg-emerald-950/60 border-emerald-700 text-emerald-200 hover:bg-emerald-950"
                        : "bg-zinc-950 border-zinc-800 text-zinc-500 hover:bg-zinc-900 hover:text-zinc-200",
                    )}
                    onClick={() => toggleKw(kw)}
                    data-testid={`kw-chip-${kw.replace(/\s+/g, "_")}`}
                  >
                    {kw}
                    <button
                      className="ml-1 opacity-60 hover:opacity-100 text-zinc-400 hover:text-red-300"
                      onClick={(e) => {
                        e.stopPropagation();
                        removeKeywordFromActive(kw);
                      }}
                      title="Remove from set"
                      data-testid={`kw-remove-${kw.replace(/\s+/g, "_")}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                );
              })}
            </div>
            <div className="flex gap-2">
              <Input
                placeholder="Add keyword or phrase and press Enter"
                value={customKw}
                onChange={(e) => setCustomKw(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addCustomKeywordToActive();
                  }
                }}
                data-testid="new-keyword-input"
              />
              <Button
                variant="secondary"
                onClick={addCustomKeywordToActive}
                data-testid="new-keyword-add-btn"
              >
                Add
              </Button>
            </div>
          </div>

          {watchlists.length > 0 && (
            <div className="border border-zinc-800 rounded-sm p-4 mb-6">
              <div className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500 mb-3">
                highlight watchlists (leave empty to use all)
              </div>
              <div className="flex flex-wrap gap-2">
                {watchlists.map((w) => {
                  const on = selectedWls.has(w.id);
                  return (
                    <button
                      key={w.id}
                      onClick={() => toggleWatchlist(w.id)}
                      className={cn(
                        "px-2.5 h-7 rounded-sm border text-xs font-mono transition-colors duration-150",
                        on
                          ? "bg-yellow-950/60 border-yellow-700 text-yellow-200"
                          : "border-zinc-800 text-zinc-400 hover:bg-zinc-900 hover:text-white",
                      )}
                      data-testid={`wl-toggle-${w.id}`}
                    >
                      {w.name} · {w.companies?.length || 0}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          <div className="flex items-center justify-between">
            <div className="text-xs text-zinc-500 font-mono">
              {selectedKw.size} keywords · {source === "BSE" ? "BSE" : "NSE Insider"}
            </div>
            <Button
              onClick={startScan}
              disabled={runningScans.length > 0}
              data-testid="start-scan-btn"
            >
              <Play className="h-4 w-4" />
              {runningScans.length > 0 ? "Scan running…" : "Start scan"}
            </Button>
          </div>
        </Card>

        {runningScans.map((s) => (
          <Card key={s.id} className="border-emerald-900/40">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Loader2 className="h-4 w-4 text-emerald-400 animate-spin" />
                <div className="text-sm font-mono uppercase tracking-[0.15em] text-emerald-300">
                  running · {s.source}
                </div>
              </div>
              <Button
                variant="danger"
                size="sm"
                onClick={() => cancelScan(s.id)}
                data-testid={`cancel-scan-${s.id}`}
              >
                <Square className="h-3.5 w-3.5" /> cancel
              </Button>
            </div>
            <div className="text-sm text-zinc-300 mb-2">
              {s.current_activity || "Fetching filings…"}
            </div>
            <ProgressBar
              done={s.processed_filings}
              total={s.total_filings}
              matches={s.matches_count}
            />
          </Card>
        ))}

        <Schedules
          keywordSets={keywordSets}
          watchlists={watchlists}
          onRanScan={loadScans}
        />
      </div>

      <div className="flex flex-col gap-4">
        <Card>
          <div className="text-xs font-mono uppercase tracking-[0.15em] text-zinc-500 mb-3">
            recent scans
          </div>
          {scanHistory.length === 0 && (
            <div className="text-sm text-zinc-500">
              No completed scans yet. Run one above.
            </div>
          )}
          <div className="flex flex-col gap-2">
            {scanHistory.slice(0, 8).map((s) => (
              <div
                key={s.id}
                className="border border-zinc-800 rounded-sm p-3 flex items-center justify-between gap-2 hover:bg-zinc-900/40 transition-colors duration-150"
                data-testid={`recent-scan-${s.id}`}
              >
                <div className="min-w-0">
                  <div className="text-sm truncate">
                    {s.name || `${s.source} · ${s.from_date} → ${s.to_date}`}
                  </div>
                  <div className="text-[11px] font-mono text-zinc-500">
                    <Badge>{s.source}</Badge>{" "}
                    <span className="ml-1">
                      {s.matches_count}/{s.total_filings} matches · {s.status}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Name-scan dialog after completion */}
      <Dialog open={!!naming} onOpenChange={(v) => !v && setNaming(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Name this scan</DialogTitle>
            <DialogDescription>
              Give it a memorable name so you can find it in Results.
            </DialogDescription>
          </DialogHeader>
          <Input
            value={nameValue}
            onChange={(e) => setNameValue(e.target.value)}
            autoFocus
            data-testid="name-scan-input"
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setNaming(null)}>
              Skip
            </Button>
            <Button onClick={saveScanName} data-testid="name-scan-save-btn">
              Save
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Create keyword set dialog */}
      <Dialog open={creatingKs} onOpenChange={setCreatingKs}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New keyword set</DialogTitle>
            <DialogDescription>
              One keyword or phrase per line, or separated by commas.
            </DialogDescription>
          </DialogHeader>
          <Input
            placeholder="Set name — e.g. Fund raising"
            value={newKsName}
            onChange={(e) => setNewKsName(e.target.value)}
            data-testid="new-ks-name-input"
          />
          <textarea
            className="min-h-[120px] w-full rounded-sm border border-zinc-800 bg-zinc-950 p-3 text-sm text-white focus:outline-none focus:ring-1 focus:ring-zinc-400"
            placeholder={"warrant\npreferential issue\nrights issue"}
            value={newKsKeywords}
            onChange={(e) => setNewKsKeywords(e.target.value)}
            data-testid="new-ks-keywords-input"
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setCreatingKs(false)}>
              Cancel
            </Button>
            <Button onClick={createKeywordSet} data-testid="new-ks-save-btn">
              Create
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
