import React, { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Play, Trash2, Clock, Power, Plus, Pencil, Check, X } from "lucide-react";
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

function formatIST(nextIso) {
  if (!nextIso) return "—";
  try {
    const d = new Date(nextIso);
    return d.toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      hour: "2-digit",
      minute: "2-digit",
      day: "2-digit",
      month: "short",
    });
  } catch {
    return nextIso;
  }
}

const EMPTY_FORM = {
  name: "",
  source: "BSE",
  keywords: "warrant, preferential issue, buyback",
  time_ist: "18:00",
  days_back: 1,
  scan_pdf_content: true,
  enabled: true,
  watchlist_ids: [],
};

export default function Schedules({ keywordSets, watchlists, onRanScan }) {
  const [schedules, setSchedules] = useState([]);
  const [editing, setEditing] = useState(null); // null | {id?, form}
  const [busy, setBusy] = useState({});
  const load = useCallback(async () => {
    const { data } = await api.get("/schedules");
    setSchedules(data);
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);

  function openCreate() {
    const defaultKeywords = (keywordSets?.[0]?.keywords || []).slice(0, 6).join(", ");
    setEditing({
      id: null,
      form: { ...EMPTY_FORM, keywords: defaultKeywords || EMPTY_FORM.keywords },
    });
  }

  function openEdit(s) {
    setEditing({
      id: s.id,
      form: {
        name: s.name,
        source: s.source,
        keywords: (s.keywords || []).join(", "),
        time_ist: s.time_ist,
        days_back: s.days_back,
        scan_pdf_content: s.scan_pdf_content,
        enabled: s.enabled,
        watchlist_ids: s.watchlist_ids || [],
      },
    });
  }

  async function save() {
    const f = editing.form;
    const kws = f.keywords
      .split(/[,\n]/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (!f.name.trim()) return toast.error("Name is required");
    if (kws.length === 0) return toast.error("At least one keyword");
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(f.time_ist))
      return toast.error("Time must be HH:MM (24h)");
    if (f.days_back < 1 || f.days_back > 30)
      return toast.error("Days back must be 1..30");
    const payload = {
      name: f.name.trim(),
      source: f.source,
      keywords: kws,
      time_ist: f.time_ist,
      days_back: Number(f.days_back),
      scan_pdf_content: !!f.scan_pdf_content,
      enabled: !!f.enabled,
      watchlist_ids: f.watchlist_ids,
    };
    try {
      if (editing.id) {
        await api.put(`/schedules/${editing.id}`, payload);
      } else {
        await api.post("/schedules", payload);
      }
      setEditing(null);
      await load();
      toast.success("Schedule saved");
    } catch (e) {
      toast.error(e.response?.data?.detail || "Save failed");
    }
  }

  async function toggleEnabled(s) {
    await api.put(`/schedules/${s.id}`, {
      name: s.name,
      source: s.source,
      keywords: s.keywords,
      scan_pdf_content: s.scan_pdf_content,
      watchlist_ids: s.watchlist_ids || [],
      days_back: s.days_back,
      time_ist: s.time_ist,
      enabled: !s.enabled,
    });
    await load();
    toast(!s.enabled ? "Schedule enabled" : "Schedule paused");
  }

  async function del(id) {
    if (!window.confirm("Delete this schedule?")) return;
    await api.delete(`/schedules/${id}`);
    await load();
  }

  async function runNow(id) {
    setBusy((b) => ({ ...b, [id]: true }));
    try {
      const { data } = await api.post(`/schedules/${id}/run-now`);
      toast.success(`Running “${data.name}” — see progress above`);
      onRanScan?.();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Cannot run — another scan is active?");
    } finally {
      setBusy((b) => ({ ...b, [id]: false }));
    }
  }

  return (
    <Card>
      <div className="flex items-center justify-between mb-4">
        <div>
          <div className="text-xs font-mono uppercase tracking-[0.15em] text-zinc-500">
            schedules
          </div>
          <div className="text-lg font-medium tracking-tight">
            Automated daily scans
          </div>
          <div className="text-xs text-zinc-500 mt-0.5">
            Runs at the chosen time (IST) every day. You can also fire any of them
            manually with <span className="font-mono text-zinc-300">run now</span>.
          </div>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={openCreate}
          data-testid="new-schedule-btn"
        >
          <Plus className="h-3.5 w-3.5" /> new schedule
        </Button>
      </div>

      {schedules.length === 0 ? (
        <div className="text-sm text-zinc-500 border border-dashed border-zinc-800 rounded-sm p-4">
          No schedules yet. Create one to run scans automatically every day.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {schedules.map((s) => (
            <div
              key={s.id}
              className={cn(
                "border rounded-sm p-3 flex flex-col gap-2 transition-colors duration-150",
                s.enabled
                  ? "border-zinc-800 bg-zinc-950/40"
                  : "border-zinc-900 bg-zinc-950/10 opacity-70",
              )}
              data-testid={`schedule-item-${s.id}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <Clock className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
                    <div className="text-sm font-medium truncate">{s.name}</div>
                  </div>
                  <div className="text-[11px] font-mono text-zinc-500 mt-0.5">
                    {s.source} · daily {s.time_ist} IST · last {s.days_back}d ·{" "}
                    {s.enabled ? (
                      <span className="text-emerald-400">active</span>
                    ) : (
                      <span className="text-zinc-500">paused</span>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <button
                    onClick={() => toggleEnabled(s)}
                    title={s.enabled ? "Pause" : "Enable"}
                    className={cn(
                      "h-7 w-7 rounded-sm border flex items-center justify-center transition-colors duration-150",
                      s.enabled
                        ? "border-zinc-700 text-emerald-400 hover:bg-zinc-900"
                        : "border-zinc-800 text-zinc-500 hover:bg-zinc-900 hover:text-white",
                    )}
                    data-testid={`schedule-toggle-${s.id}`}
                  >
                    <Power className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => openEdit(s)}
                    title="Edit"
                    className="h-7 w-7 rounded-sm border border-zinc-800 text-zinc-400 hover:bg-zinc-900 hover:text-white transition-colors duration-150 flex items-center justify-center"
                    data-testid={`schedule-edit-${s.id}`}
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => del(s.id)}
                    title="Delete"
                    className="h-7 w-7 rounded-sm border border-zinc-800 text-zinc-500 hover:bg-red-950 hover:text-red-300 hover:border-red-900 transition-colors duration-150 flex items-center justify-center"
                    data-testid={`schedule-delete-${s.id}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
              <div className="flex flex-wrap gap-1">
                {(s.keywords || []).slice(0, 6).map((k) => (
                  <Badge key={k}>{k}</Badge>
                ))}
                {s.keywords && s.keywords.length > 6 && (
                  <Badge>+{s.keywords.length - 6}</Badge>
                )}
              </div>
              <div className="flex items-center justify-between mt-1">
                <div className="text-[11px] font-mono text-zinc-500">
                  next: <span className="text-zinc-300">{formatIST(s.next_run_at)}</span>
                  {s.last_run_at && (
                    <>
                      {" · last: "}
                      <span className="text-zinc-400">{formatIST(s.last_run_at)}</span>
                    </>
                  )}
                </div>
                <Button
                  size="sm"
                  onClick={() => runNow(s.id)}
                  disabled={busy[s.id]}
                  data-testid={`schedule-runnow-${s.id}`}
                >
                  <Play className="h-3.5 w-3.5" />
                  {busy[s.id] ? "starting…" : "run now"}
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create / Edit dialog */}
      <Dialog open={!!editing} onOpenChange={(v) => !v && setEditing(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>
              {editing?.id ? "Edit schedule" : "New schedule"}
            </DialogTitle>
            <DialogDescription>
              Runs once a day at the chosen IST time. Window = last N days ending
              today. You can also click <span className="font-mono">run now</span> anytime.
            </DialogDescription>
          </DialogHeader>
          {editing && (
            <div className="flex flex-col gap-3">
              <label className="flex flex-col gap-1.5">
                <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                  name
                </span>
                <Input
                  autoFocus
                  value={editing.form.name}
                  onChange={(e) =>
                    setEditing((s) => ({ ...s, form: { ...s.form, name: e.target.value } }))
                  }
                  placeholder="Daily warrant / preferential scan"
                  data-testid="schedule-name-input"
                />
              </label>
              <div className="grid grid-cols-3 gap-3">
                <label className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                    source
                  </span>
                  <select
                    className="h-9 rounded-sm border border-zinc-800 bg-zinc-950 px-2 text-sm text-white focus:outline-none focus:ring-1 focus:ring-zinc-400"
                    value={editing.form.source}
                    onChange={(e) =>
                      setEditing((s) => ({
                        ...s,
                        form: { ...s.form, source: e.target.value },
                      }))
                    }
                    data-testid="schedule-source-select"
                  >
                    <option value="BSE">BSE filings</option>
                    <option value="NSE_INSIDER">NSE insider</option>
                  </select>
                </label>
                <label className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                    time (IST 24h)
                  </span>
                  <Input
                    type="time"
                    value={editing.form.time_ist}
                    onChange={(e) =>
                      setEditing((s) => ({
                        ...s,
                        form: { ...s.form, time_ist: e.target.value },
                      }))
                    }
                    data-testid="schedule-time-input"
                  />
                </label>
                <label className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                    look-back (days)
                  </span>
                  <Input
                    type="number"
                    min="1"
                    max="30"
                    value={editing.form.days_back}
                    onChange={(e) =>
                      setEditing((s) => ({
                        ...s,
                        form: { ...s.form, days_back: Number(e.target.value) },
                      }))
                    }
                    data-testid="schedule-daysback-input"
                  />
                </label>
              </div>
              <label className="flex flex-col gap-1.5">
                <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                  keywords (comma or new-line separated)
                </span>
                <textarea
                  className="min-h-[80px] w-full rounded-sm border border-zinc-800 bg-zinc-950 p-3 text-sm text-white focus:outline-none focus:ring-1 focus:ring-zinc-400"
                  value={editing.form.keywords}
                  onChange={(e) =>
                    setEditing((s) => ({ ...s, form: { ...s.form, keywords: e.target.value } }))
                  }
                  data-testid="schedule-keywords-input"
                />
              </label>
              {watchlists?.length > 0 && (
                <div className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                    highlight watchlists (leave empty = use all)
                  </span>
                  <div className="flex flex-wrap gap-2">
                    {watchlists.map((w) => {
                      const on = editing.form.watchlist_ids.includes(w.id);
                      return (
                        <button
                          key={w.id}
                          type="button"
                          onClick={() =>
                            setEditing((s) => ({
                              ...s,
                              form: {
                                ...s.form,
                                watchlist_ids: on
                                  ? s.form.watchlist_ids.filter((x) => x !== w.id)
                                  : [...s.form.watchlist_ids, w.id],
                              },
                            }))
                          }
                          className={cn(
                            "px-2.5 h-7 rounded-sm border text-xs font-mono transition-colors duration-150",
                            on
                              ? "bg-yellow-950/60 border-yellow-700 text-yellow-200"
                              : "border-zinc-800 text-zinc-400 hover:bg-zinc-900 hover:text-white",
                          )}
                          data-testid={`schedule-wl-toggle-${w.id}`}
                        >
                          {w.name}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
              <div className="grid grid-cols-2 gap-3">
                <label className="flex items-center gap-2 h-9 border border-zinc-800 rounded-sm bg-zinc-950 px-3">
                  <Checkbox
                    checked={editing.form.scan_pdf_content}
                    onCheckedChange={(v) =>
                      setEditing((s) => ({
                        ...s,
                        form: { ...s.form, scan_pdf_content: !!v },
                      }))
                    }
                    data-testid="schedule-pdf-checkbox"
                  />
                  <span className="text-xs text-zinc-300">deep PDF scan</span>
                </label>
                <label className="flex items-center gap-2 h-9 border border-zinc-800 rounded-sm bg-zinc-950 px-3">
                  <Checkbox
                    checked={editing.form.enabled}
                    onCheckedChange={(v) =>
                      setEditing((s) => ({ ...s, form: { ...s.form, enabled: !!v } }))
                    }
                    data-testid="schedule-enabled-checkbox"
                  />
                  <span className="text-xs text-zinc-300">enabled</span>
                </label>
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="secondary" onClick={() => setEditing(null)}>
                  Cancel
                </Button>
                <Button onClick={save} data-testid="schedule-save-btn">
                  Save
                </Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </Card>
  );
}
