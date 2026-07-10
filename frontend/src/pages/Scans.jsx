import React, { useEffect, useMemo, useState, useCallback } from "react";
import { toast } from "sonner";
import { Play, Square, Loader2, X, Plus } from "lucide-react";
import { api } from "../lib/api";
import { Card } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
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
import ReachabilityBanner from "../components/ReachabilityBanner";

const SOURCES = [
  { id: "BSE", label: "BSE Company Filings" },
  { id: "NSE_INSIDER", label: "NSE Insider Trading" },
];

function isoToday(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() - offsetDays);
  return d.toISOString().slice(0, 10);
}

const Label = ({ children }) => (
  <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light">
    {children}
  </span>
);

function ProgressBar({ done, total, matches }) {
  const pct = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0;
  return (
    <div className="w-full" data-testid="scan-progress-bar">
      <div className="flex items-center justify-between mb-1.5 text-xs font-mono text-olive">
        <span>{pct}%</span>
        <span>{done}/{total || "…"} filings · {matches} matches</span>
      </div>
      <div className="h-2 w-full rounded-pill bg-green-soft border border-green-border/50 overflow-hidden">
        <div
          className="h-full bg-olive transition-all duration-300"
          style={{ width: `${pct}%` }}
        />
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
  const [naming, setNaming] = useState(null);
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

  useEffect(() => {
    if (runningScans.length === 0) return;
    const t = setInterval(async () => {
      try {
        const updated = await Promise.all(
          runningScans.map((s) => api.get(`/scans/${s.id}`).then((r) => r.data)),
        );
        const still = updated.filter((s) => s.status === "running");
        const finished = updated.filter((s) => s.status !== "running");
        setRunningScans(still);
        if (finished.length) {
          finished.forEach((s) => {
            if (s.status === "completed") {
              toast.success(`Scan finished · ${s.matches_count} matches / ${s.total_filings} filings`);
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
      } catch (e) { /* poll error, retry later */ }
    }, 1200);
    return () => clearInterval(t);
  }, [runningScans, loadScans, onScanComplete]);

  function buildDefaultName(scan) {
    const src = scan.source === "BSE" ? "BSE" : "NSE-Insider";
    const now = new Date().toISOString().replace("T", " ").slice(0, 16);
    return `${src} · ${scan.from_date} → ${scan.to_date} · ${now}`;
  }

  function toggleKw(kw) {
    setSelectedKw((prev) => {
      const s = new Set(prev);
      if (s.has(kw)) s.delete(kw); else s.add(kw);
      return s;
    });
  }

  function toggleWatchlist(id) {
    setSelectedWls((prev) => {
      const s = new Set(prev);
      if (s.has(id)) s.delete(id); else s.add(id);
      return s;
    });
  }

  async function addCustomKeywordToActive() {
    const kw = customKw.trim();
    if (!kw || !activeKs) return;
    if (activeKs.keywords.includes(kw)) { toast("Keyword already exists"); setCustomKw(""); return; }
    const next = [...activeKs.keywords, kw];
    await api.put(`/keyword-sets/${activeKs.id}`, { name: activeKs.name, keywords: next });
    setCustomKw("");
    await loadKeywordSets();
    setSelectedKw((prev) => new Set([...prev, kw]));
  }

  async function removeKeywordFromActive(kw) {
    if (!activeKs) return;
    const next = activeKs.keywords.filter((k) => k !== kw);
    await api.put(`/keyword-sets/${activeKs.id}`, { name: activeKs.name, keywords: next });
    await loadKeywordSets();
    setSelectedKw((prev) => { const s = new Set(prev); s.delete(kw); return s; });
  }

  async function createKeywordSet() {
    const kws = newKsKeywords.split(/[,\n]/).map((s) => s.trim()).filter(Boolean);
    const { data } = await api.post("/keyword-sets", {
      name: newKsName.trim() || "Untitled set", keywords: kws,
    });
    setCreatingKs(false); setNewKsName(""); setNewKsKeywords("");
    await loadKeywordSets();
    setActiveKsId(data.id);
    setSelectedKw(new Set(data.keywords));
    toast.success("Keyword set created");
  }

  async function startScan() {
    if (runningScans.length > 0) { toast.error("A scan is already running."); return; }
    const kws = Array.from(selectedKw);
    if (kws.length === 0) { toast.error("Select at least one keyword"); return; }
    try {
      const { data } = await api.post("/scans", {
        source, from_date: fromDate, to_date: toDate,
        keywords: kws, scan_pdf_content: scanPdf,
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
    await api.post(`/scans/${naming.id}/name`, {
      name: nameValue.trim() || naming.defaultName,
    });
    setNaming(null);
    await loadScans();
    onScanComplete?.();
    toast.success("Scan saved to Results");
  }

  return (
    <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_380px] gap-6">
      <div className="flex flex-col gap-6">
        <ReachabilityBanner onDemoLoaded={() => { loadScans(); onScanComplete?.(); }} />
        <Card>
          <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
            <div>
              <Label>new scan</Label>
              <div className="font-sans text-2xl font-semibold text-ink mt-1">Configure &amp; run</div>
            </div>
            <div className="flex items-center gap-2">
              {SOURCES.map((s) => (
                <button
                  key={s.id}
                  data-testid={`source-${s.id}`}
                  onClick={() => setSource(s.id)}
                  className={cn(
                    "h-10 px-4 rounded-pill border text-sm font-semibold transition-all duration-150",
                    source === s.id
                      ? "bg-olive text-white border-olive-deep shadow-sm"
                      : "bg-white border-green-border text-olive hover:bg-green-soft",
                  )}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-5">
            <label className="flex flex-col gap-1.5">
              <Label>from date</Label>
              <Input type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} data-testid="scan-from-date" />
            </label>
            <label className="flex flex-col gap-1.5">
              <Label>to date</Label>
              <Input type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} data-testid="scan-to-date" />
            </label>
            <label className="flex flex-col gap-1.5">
              <Label>keyword set</Label>
              <select
                className="h-10 rounded-md bg-olive text-white border border-olive-deep px-3 text-sm focus:outline-none focus:ring-2 focus:ring-olive-light/70"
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
                  <option key={k.id} value={k.id}>{k.name} ({k.keywords.length})</option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1.5">
              <Label>deep pdf scan</Label>
              <div className="h-10 flex items-center gap-2.5 border border-olive-deep rounded-md bg-olive text-white px-3">
                <Checkbox
                  id="pdf-check"
                  checked={scanPdf}
                  onCheckedChange={(v) => setScanPdf(!!v)}
                  data-testid="scan-pdf-content"
                />
                <label htmlFor="pdf-check" className="text-xs cursor-pointer">read PDFs in-memory</label>
              </div>
            </label>
          </div>

          {/* Keyword chips */}
          <div className="border border-green-border rounded-xl p-4 mb-5 bg-white/70">
            <div className="flex items-center justify-between mb-3">
              <Label>keywords — click to toggle for this scan</Label>
              <Button size="sm" variant="secondary" onClick={() => setCreatingKs(true)} data-testid="new-keyword-set-btn">
                <Plus className="h-3.5 w-3.5" /> new set
              </Button>
            </div>
            <div className="flex flex-wrap gap-1.5 mb-3" data-testid="keyword-chips">
              {(activeKs?.keywords || []).map((kw) => {
                const on = selectedKw.has(kw);
                return (
                  <span
                    key={kw}
                    onClick={() => toggleKw(kw)}
                    className={cn(
                      "group inline-flex items-center gap-1 pl-3 pr-1 py-1 rounded-pill border text-xs font-medium cursor-pointer transition-colors duration-150",
                      on
                        ? "bg-green text-ink border-green-border shadow-sm"
                        : "bg-white text-olive-light border-green-border/60 hover:bg-green-soft",
                    )}
                    data-testid={`kw-chip-${kw.replace(/\s+/g, "_")}`}
                  >
                    {kw}
                    <button
                      className="ml-1 h-4 w-4 rounded-full flex items-center justify-center opacity-60 hover:opacity-100 hover:bg-magenta hover:text-white transition-colors"
                      onClick={(e) => { e.stopPropagation(); removeKeywordFromActive(kw); }}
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
                onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addCustomKeywordToActive(); } }}
                data-testid="new-keyword-input"
              />
              <Button variant="secondary" onClick={addCustomKeywordToActive} data-testid="new-keyword-add-btn">Add</Button>
            </div>
          </div>

          {watchlists.length > 0 && (
            <div className="border border-green-border rounded-xl p-4 mb-5 bg-white/70">
              <div className="mb-3"><Label>highlight watchlists (empty = use all)</Label></div>
              <div className="flex flex-wrap gap-2">
                {watchlists.map((w) => {
                  const on = selectedWls.has(w.id);
                  return (
                    <button
                      key={w.id}
                      onClick={() => toggleWatchlist(w.id)}
                      className={cn(
                        "px-3 h-8 rounded-pill border text-xs font-semibold transition-colors duration-150",
                        on
                          ? "bg-magenta text-white border-magenta-deep"
                          : "bg-white text-olive border-green-border hover:bg-green-soft",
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
            <div className="text-xs font-mono text-olive">
              {selectedKw.size} keywords · {source === "BSE" ? "BSE" : "NSE Insider"}
            </div>
            <Button
              onClick={startScan}
              disabled={runningScans.length > 0}
              size="lg"
              variant="olive"
              data-testid="start-scan-btn"
            >
              <Play className="h-4 w-4" />
              {runningScans.length > 0 ? "Scan running…" : "Start scan"}
            </Button>
          </div>
        </Card>

        {runningScans.map((s) => (
          <Card key={s.id} className="border-magenta-soft">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Loader2 className="h-4 w-4 text-magenta animate-spin" />
                <Label>running · {s.source}</Label>
              </div>
              <Button variant="danger" size="sm" onClick={() => cancelScan(s.id)} data-testid={`cancel-scan-${s.id}`}>
                <Square className="h-3.5 w-3.5" /> cancel
              </Button>
            </div>
            <div className="text-sm text-ink mb-2">{s.current_activity || "Fetching filings…"}</div>
            <ProgressBar done={s.processed_filings} total={s.total_filings} matches={s.matches_count} />
          </Card>
        ))}

        <Schedules keywordSets={keywordSets} watchlists={watchlists} onRanScan={loadScans} />
      </div>

      <div className="flex flex-col gap-4">
        <Card>
          <div className="mb-3"><Label>recent scans</Label></div>
          {scanHistory.length === 0 && (
            <p className="text-sm text-olive">No completed scans yet. Run one above.</p>
          )}
          <div className="flex flex-col gap-2">
            {scanHistory.slice(0, 8).map((s) => (
              <div
                key={s.id}
                className="border border-green-border/60 rounded-xl p-3 hover:bg-green-soft/40 transition-colors"
                data-testid={`recent-scan-${s.id}`}
              >
                <div className="text-sm truncate text-ink font-medium">
                  {s.name || `${s.source} · ${s.from_date} → ${s.to_date}`}
                </div>
                <div className="text-[11px] font-mono text-olive-light mt-1">
                  {s.source} · {s.matches_count}/{s.total_filings} · {s.status}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Dialog open={!!naming} onOpenChange={(v) => !v && setNaming(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Name this scan</DialogTitle>
            <DialogDescription>Give it a memorable name so you can find it in Results.</DialogDescription>
          </DialogHeader>
          <Input autoFocus value={nameValue} onChange={(e) => setNameValue(e.target.value)} data-testid="name-scan-input" />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setNaming(null)}>Skip</Button>
            <Button onClick={saveScanName} data-testid="name-scan-save-btn">Save</Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={creatingKs} onOpenChange={setCreatingKs}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New keyword set</DialogTitle>
            <DialogDescription>One keyword or phrase per line, or separated by commas.</DialogDescription>
          </DialogHeader>
          <Input placeholder="Set name — e.g. Fund raising" value={newKsName} onChange={(e) => setNewKsName(e.target.value)} data-testid="new-ks-name-input" />
          <textarea
            className="min-h-[120px] w-full rounded-md bg-olive text-white border border-olive-deep p-3 text-sm focus:outline-none focus:ring-2 focus:ring-olive-light/70"
            placeholder={"warrant\npreferential issue\nrights issue"}
            value={newKsKeywords}
            onChange={(e) => setNewKsKeywords(e.target.value)}
            data-testid="new-ks-keywords-input"
          />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setCreatingKs(false)}>Cancel</Button>
            <Button onClick={createKeywordSet} data-testid="new-ks-save-btn">Create</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
