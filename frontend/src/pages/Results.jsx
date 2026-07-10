import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { FileSpreadsheet, FileText, Trash2, ExternalLink, Star } from "lucide-react";
import { api } from "../lib/api";
import { Card } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Badge } from "../components/ui/badge";
import { cn } from "../lib/utils";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;

export default function Results({ refreshKey }) {
  const [scans, setScans] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [filter, setFilter] = useState("all"); // all | watchlist

  const load = useCallback(async () => {
    const { data } = await api.get("/scans");
    const finished = data.filter((s) => s.status !== "running");
    setScans(finished);
    if (!activeId && finished.length > 0) setActiveId(finished[0].id);
  }, [activeId]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  useEffect(() => {
    if (!activeId) {
      setDetail(null);
      return;
    }
    api.get(`/scans/${activeId}`).then((r) => setDetail(r.data));
  }, [activeId]);

  async function del(id) {
    if (!window.confirm("Delete this scan and all its matches?")) return;
    await api.delete(`/scans/${id}`);
    if (activeId === id) setActiveId(null);
    await load();
    toast.success("Scan deleted");
  }

  const matches = (detail?.matches || []).filter((m) => {
    if (filter === "watchlist") return m.in_watchlist;
    return true;
  });

  return (
    <div className="grid grid-cols-1 xl:grid-cols-[360px_minmax(0,1fr)] gap-6">
      <Card>
        <div className="flex items-center justify-between mb-3">
          <div className="text-xs font-mono uppercase tracking-[0.15em] text-zinc-500">
            past scans
          </div>
          <div className="text-[11px] font-mono text-zinc-500">
            {scans.length} total
          </div>
        </div>
        {scans.length === 0 && (
          <div className="text-sm text-zinc-500">
            No completed scans yet.
          </div>
        )}
        <div className="flex flex-col gap-1.5">
          {scans.map((s) => {
            const on = s.id === activeId;
            const stat =
              s.status === "completed" ? "match" : s.status === "error" ? "alert" : "default";
            return (
              <div
                key={s.id}
                role="button"
                tabIndex={0}
                onClick={() => setActiveId(s.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setActiveId(s.id);
                  }
                }}
                className={cn(
                  "text-left border rounded-sm px-3 py-2.5 transition-colors duration-150 cursor-pointer focus:outline-none focus:ring-1 focus:ring-zinc-400",
                  on
                    ? "bg-zinc-900 border-zinc-700"
                    : "border-zinc-800 hover:bg-zinc-900/60",
                )}
                data-testid={`scan-item-${s.id}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm truncate">
                    {s.name || `${s.source} · ${s.from_date} → ${s.to_date}`}
                  </span>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      del(s.id);
                    }}
                    className="text-zinc-500 hover:text-red-400"
                    data-testid={`scan-delete-${s.id}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="mt-1 flex items-center gap-2 text-[11px] font-mono text-zinc-500">
                  <Badge variant={stat}>{s.source}</Badge>
                  <span>{s.matches_count}/{s.total_filings}</span>
                  <span className="text-zinc-600">·</span>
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
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="text-xs font-mono uppercase tracking-[0.15em] text-zinc-500 mb-1">
                    {detail.source} · {detail.status}
                  </div>
                  <div className="text-2xl font-semibold tracking-tight">
                    {detail.name || `Scan ${detail.id.slice(-6)}`}
                  </div>
                  <div className="text-sm text-zinc-400 mt-1 font-mono">
                    {detail.from_date} → {detail.to_date} · {detail.matches_count} matches /{" "}
                    {detail.total_filings} filings
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {(detail.keywords || []).map((k) => (
                      <Badge key={k}>{k}</Badge>
                    ))}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`${BACKEND_URL}/api/scans/${detail.id}/export/excel`}
                    target="_blank"
                    rel="noreferrer"
                    data-testid="export-excel-btn"
                  >
                    <Button variant="secondary" size="sm">
                      <FileSpreadsheet className="h-4 w-4" /> excel
                    </Button>
                  </a>
                  <a
                    href={`${BACKEND_URL}/api/scans/${detail.id}/export/pdf`}
                    target="_blank"
                    rel="noreferrer"
                    data-testid="export-pdf-btn"
                  >
                    <Button size="sm">
                      <FileText className="h-4 w-4" /> pdf
                    </Button>
                  </a>
                </div>
              </div>
            </Card>

            <Card className="p-0">
              <div className="flex items-center justify-between px-4 py-3 border-b border-zinc-800">
                <div className="text-xs font-mono uppercase tracking-[0.15em] text-zinc-500">
                  matches
                </div>
                <div className="flex items-center gap-1">
                  {["all", "watchlist"].map((f) => (
                    <button
                      key={f}
                      onClick={() => setFilter(f)}
                      className={cn(
                        "px-2 h-7 rounded-sm text-[11px] font-mono uppercase tracking-[0.15em] transition-colors duration-150 border",
                        filter === f
                          ? "bg-zinc-900 border-zinc-700 text-white"
                          : "border-transparent text-zinc-500 hover:bg-zinc-900 hover:text-white",
                      )}
                      data-testid={`filter-${f}`}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </div>
              {matches.length === 0 ? (
                <div className="p-6 text-sm text-zinc-500">
                  No matches to display.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500 bg-zinc-950">
                        <th className="text-left px-4 py-2 font-normal">Company</th>
                        <th className="text-left px-4 py-2 font-normal">Code</th>
                        <th className="text-left px-4 py-2 font-normal">Filing date</th>
                        <th className="text-left px-4 py-2 font-normal">Keywords</th>
                        <th className="text-left px-4 py-2 font-normal">Headline / Snippet</th>
                        <th className="text-right px-4 py-2 font-normal">Doc</th>
                      </tr>
                    </thead>
                    <tbody>
                      {matches.map((m, i) => (
                        <tr
                          key={i}
                          className={cn(
                            "border-t border-zinc-800 align-top hover:bg-zinc-900/40 transition-colors duration-150",
                            m.in_watchlist &&
                              "border-l-2 border-l-yellow-400 bg-yellow-950/10",
                          )}
                          data-testid={`match-row-${i}`}
                        >
                          <td className="px-4 py-2.5 font-medium">
                            <div className="flex items-center gap-1.5">
                              {m.in_watchlist && (
                                <Star className="h-3.5 w-3.5 text-yellow-400 shrink-0" />
                              )}
                              <span>{m.company_name}</span>
                            </div>
                            {m.in_watchlist && m.watchlist_names?.length > 0 && (
                              <div className="mt-1 flex flex-wrap gap-1">
                                {m.watchlist_names.map((w) => (
                                  <Badge key={w} variant="watchlist">
                                    {w}
                                  </Badge>
                                ))}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-xs">
                            {m.scrip_code && <Badge>{m.scrip_code}</Badge>}
                            {m.nse_symbol && <Badge>{m.nse_symbol}</Badge>}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-xs text-zinc-400">
                            {(m.filing_date || "").slice(0, 19)}
                          </td>
                          <td className="px-4 py-2.5">
                            <div className="flex flex-wrap gap-1">
                              {(m.matched_keywords || []).map((k) => (
                                <Badge key={k} variant="match">
                                  {k}
                                </Badge>
                              ))}
                            </div>
                          </td>
                          <td className="px-4 py-2.5 max-w-[520px]">
                            <div className="text-sm">{m.headline}</div>
                            {m.snippet && (
                              <div className="text-xs text-zinc-500 mt-1 italic">
                                {m.snippet}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-2.5 text-right">
                            {m.pdf_url && (
                              <a
                                href={m.pdf_url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-zinc-400 hover:text-white transition-colors"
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
            <div className="text-sm text-zinc-500">
              Select a scan from the left, or run one in the Scans tab.
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
