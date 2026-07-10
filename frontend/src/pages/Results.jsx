import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import {
  FileSpreadsheet,
  FileText,
  Trash2,
  ExternalLink,
  Star,
  Layers,
} from "lucide-react";
import { api } from "../lib/api";
import { Card } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Badge } from "../components/ui/badge";
import { cn } from "../lib/utils";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;

const Label = ({ children }) => (
  <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light">
    {children}
  </span>
);

export default function Results({ refreshKey }) {
  const [scans, setScans] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [filter, setFilter] = useState("all");

  const load = useCallback(async () => {
    const { data } = await api.get("/scans");
    const finished = data.filter((s) => s.status !== "running");
    setScans(finished);
    if (!activeId && finished.length > 0) setActiveId(finished[0].id);
  }, [activeId]);

  useEffect(() => { load(); }, [load, refreshKey]);

  useEffect(() => {
    if (!activeId) { setDetail(null); return; }
    api.get(`/scans/${activeId}`).then((r) => setDetail(r.data));
  }, [activeId]);

  async function del(id) {
    if (!window.confirm("Delete this scan and all its matches?")) return;
    await api.delete(`/scans/${id}`);
    if (activeId === id) setActiveId(null);
    await load();
    toast.success("Scan deleted");
  }

  async function download(url) {
    // Because we're using cookie-auth, use fetch with credentials + Blob
    const res = await fetch(url, { credentials: "include" });
    if (!res.ok) { toast.error("Download failed"); return; }
    const blob = await res.blob();
    const disp = res.headers.get("Content-Disposition") || "";
    const m = /filename="([^"]+)"/.exec(disp);
    const name = m ? m[1] : "download.bin";
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }

  const matches = (detail?.matches || []).filter((m) => filter === "watchlist" ? m.in_watchlist : true);
  const deepDives = detail?.deep_dives || [];

  return (
    <div className="grid grid-cols-1 xl:grid-cols-[360px_minmax(0,1fr)] gap-6">
      <Card>
        <div className="flex items-center justify-between mb-3">
          <Label>past scans</Label>
          <span className="text-[11px] font-mono text-olive-light">{scans.length} total</span>
        </div>
        {scans.length === 0 && (
          <p className="text-sm text-olive">No completed scans yet.</p>
        )}
        <div className="flex flex-col gap-2">
          {scans.map((s) => {
            const on = s.id === activeId;
            return (
              <div
                key={s.id}
                role="button"
                tabIndex={0}
                onClick={() => setActiveId(s.id)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setActiveId(s.id); } }}
                className={cn(
                  "border rounded-xl px-3 py-2.5 cursor-pointer transition-colors",
                  on ? "bg-green border-green-border shadow-sm"
                     : "bg-white border-green-border/50 hover:bg-green-soft/60",
                )}
                data-testid={`scan-item-${s.id}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm truncate text-ink font-medium">
                    {s.name || `${s.source} · ${s.from_date} → ${s.to_date}`}
                  </span>
                  <button
                    onClick={(e) => { e.stopPropagation(); del(s.id); }}
                    className="text-olive-light hover:text-magenta-deep"
                    data-testid={`scan-delete-${s.id}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="mt-1.5 flex items-center gap-1.5 text-[11px] font-mono text-olive-light">
                  <Badge variant="olive">{s.source}</Badge>
                  <span>{s.matches_count}/{s.total_filings}</span>
                  <span>·</span>
                  <span>{s.status}</span>
                </div>
              </div>
            );
          })}
        </div>
      </Card>

      <div className="flex flex-col gap-4">
        {detail ? (
          <>
            <Card>
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <Label>{detail.source} · {detail.status}</Label>
                  <div className="font-sans text-3xl font-semibold text-ink mt-1">
                    {detail.name || `Scan ${detail.id.slice(-6)}`}
                  </div>
                  <div className="mt-1 text-sm font-mono text-olive">
                    {detail.from_date} → {detail.to_date} · <span className="text-ink font-semibold">{detail.matches_count}</span> matches / {detail.total_filings} filings
                  </div>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {(detail.keywords || []).map((k) => (
                      <Badge key={k} variant="olive">{k}</Badge>
                    ))}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => download(`${BACKEND_URL}/api/scans/${detail.id}/export/excel`)}
                    data-testid="export-excel-btn"
                  >
                    <FileSpreadsheet className="h-4 w-4" /> Excel
                  </Button>
                  <Button
                    size="sm"
                    onClick={() => download(`${BACKEND_URL}/api/scans/${detail.id}/export/pdf`)}
                    data-testid="export-pdf-btn"
                  >
                    <FileText className="h-4 w-4" /> PDF
                  </Button>
                </div>
              </div>
            </Card>

            {/* Per-company 3-month deep dive PDFs */}
            {deepDives.length > 0 && (
              <Card tone="lavender">
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    <Layers className="h-4 w-4 text-magenta-deep" />
                    <div>
                      <Label>watchlist deep-dives</Label>
                      <div className="text-base font-semibold text-ink">3-month per-company reports</div>
                    </div>
                  </div>
                  <Badge variant="watchlist">{deepDives.length}</Badge>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {deepDives.map((d, i) => (
                    <div
                      key={i}
                      className="border border-magenta-soft bg-white rounded-xl p-3 flex items-center justify-between gap-2"
                      data-testid={`deep-dive-${i}`}
                    >
                      <div className="min-w-0">
                        <div className="text-sm font-semibold text-ink truncate">
                          {d.company_name}
                        </div>
                        <div className="text-[11px] font-mono text-olive mt-0.5">
                          {d.source} · {d.from_date} → {d.to_date} · {(d.matches || []).length} matches
                        </div>
                      </div>
                      <Button
                        size="sm"
                        variant="magenta"
                        onClick={() => download(`${BACKEND_URL}/api/scans/${detail.id}/deep-dive/${i}/pdf`)}
                        data-testid={`deep-dive-pdf-${i}`}
                      >
                        <FileText className="h-3.5 w-3.5" /> PDF
                      </Button>
                    </div>
                  ))}
                </div>
              </Card>
            )}

            <Card className="!p-0 overflow-hidden">
              <div className="flex items-center justify-between px-5 py-3 border-b border-green-border/60 bg-green-soft/40">
                <Label>matches</Label>
                <div className="flex items-center gap-1">
                  {["all", "watchlist"].map((f) => (
                    <button
                      key={f}
                      onClick={() => setFilter(f)}
                      className={cn(
                        "px-3 h-7 rounded-pill text-[11px] font-mono uppercase tracking-[0.15em] transition-colors border",
                        filter === f
                          ? "bg-olive text-white border-olive-deep"
                          : "bg-white text-olive border-green-border/60 hover:bg-green-soft",
                      )}
                      data-testid={`filter-${f}`}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </div>
              {matches.length === 0 ? (
                <div className="p-6 text-sm text-olive">No matches to display.</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light bg-white">
                        <th className="text-left px-4 py-2.5 font-normal">Company</th>
                        <th className="text-left px-4 py-2.5 font-normal">Code</th>
                        <th className="text-left px-4 py-2.5 font-normal">Filing date</th>
                        <th className="text-left px-4 py-2.5 font-normal">Keywords</th>
                        <th className="text-left px-4 py-2.5 font-normal">Headline / Snippet</th>
                        <th className="text-right px-4 py-2.5 font-normal">Doc</th>
                      </tr>
                    </thead>
                    <tbody>
                      {matches.map((m, i) => (
                        <tr
                          key={i}
                          className={cn(
                            "border-t border-green-border/50 align-top hover:bg-green-soft/30 transition-colors",
                            m.in_watchlist && "border-l-4 border-l-magenta bg-lavender-soft/25",
                          )}
                          data-testid={`match-row-${i}`}
                        >
                          <td className="px-4 py-3 font-medium text-ink">
                            <div className="flex items-center gap-1.5">
                              {m.in_watchlist && (
                                <Star className="h-3.5 w-3.5 text-magenta fill-magenta shrink-0" />
                              )}
                              <span>{m.company_name}</span>
                            </div>
                            {m.in_watchlist && m.watchlist_names?.length > 0 && (
                              <div className="mt-1 flex flex-wrap gap-1">
                                {m.watchlist_names.map((w) => (
                                  <Badge key={w} variant="watchlist">{w}</Badge>
                                ))}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1">
                              {m.scrip_code && <Badge variant="olive">{m.scrip_code}</Badge>}
                              {m.nse_symbol && <Badge variant="olive">{m.nse_symbol}</Badge>}
                            </div>
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-olive">
                            {(m.filing_date || "").slice(0, 19)}
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1">
                              {(m.matched_keywords || []).map((k) => (
                                <Badge key={k} variant="match">{k}</Badge>
                              ))}
                            </div>
                          </td>
                          <td className="px-4 py-3 max-w-[560px]">
                            <div className="text-sm text-ink">{m.headline}</div>
                            {m.snippet && (
                              <div className="text-xs text-olive mt-1 italic">{m.snippet}</div>
                            )}
                          </td>
                          <td className="px-4 py-3 text-right">
                            {m.pdf_url && (
                              <a
                                href={m.pdf_url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-olive hover:text-ink transition-colors"
                                data-testid={`pdf-link-${i}`}
                              >
                                <ExternalLink className="h-4 w-4 inline" />
                              </a>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </>
        ) : (
          <Card>
            <p className="text-sm text-olive">
              Select a scan from the left, or run one in the Scans tab.
            </p>
          </Card>
        )}
      </div>
    </div>
  );
}
