import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Play, Trash2, Clock, Power, Plus, Pencil } from "lucide-react";
import { api } from "../lib/api";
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

function formatIST(iso) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      hour: "2-digit", minute: "2-digit", day: "2-digit", month: "short",
    });
  } catch { return iso; }
}

const EMPTY_FORM = {
  name: "", source: "BSE",
  keywords: "warrant, preferential issue, buyback",
  time_ist: "18:00", days_back: 1,
  scan_pdf_content: true, enabled: true, watchlist_ids: [],
};

const Label = ({ children }) => (
  <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-black/70">
    {children}
  </span>
);

export default function Schedules({ keywordSets, watchlists, onRanScan }) {
  const [schedules, setSchedules] = useState([]);
  const [editing, setEditing] = useState(null);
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
    setEditing({ id: null, form: { ...EMPTY_FORM, keywords: defaultKeywords || EMPTY_FORM.keywords } });
  }

  function openEdit(s) {
    setEditing({
      id: s.id,
      form: {
        name: s.name, source: s.source,
        keywords: (s.keywords || []).join(", "),
        time_ist: s.time_ist, days_back: s.days_back,
        scan_pdf_content: s.scan_pdf_content, enabled: s.enabled,
        watchlist_ids: s.watchlist_ids || [],
      },
    });
  }

  async function save() {
    const f = editing.form;
    const kws = f.keywords.split(/[,\n]/).map((s) => s.trim()).filter(Boolean);
    if (!f.name.trim()) return toast.error("Name is required");
    if (kws.length === 0) return toast.error("At least one keyword");
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(f.time_ist)) return toast.error("Time must be HH:MM (24h)");
    if (f.days_back < 1 || f.days_back > 30) return toast.error("Days back must be 1..30");
    const payload = {
      name: f.name.trim(), source: f.source, keywords: kws,
      time_ist: f.time_ist, days_back: Number(f.days_back),
      scan_pdf_content: !!f.scan_pdf_content, enabled: !!f.enabled,
      watchlist_ids: f.watchlist_ids,
    };
    try {
      if (editing.id) await api.put(`/schedules/${editing.id}`, payload);
      else await api.post("/schedules", payload);
      setEditing(null);
      await load();
      toast.success("Schedule saved");
    } catch (e) {
      toast.error(e.response?.data?.detail || "Save failed");
    }
  }

  async function toggleEnabled(s) {
    await api.put(`/schedules/${s.id}`, {
      name: s.name, source: s.source, keywords: s.keywords,
      scan_pdf_content: s.scan_pdf_content, watchlist_ids: s.watchlist_ids || [],
      days_back: s.days_back, time_ist: s.time_ist, enabled: !s.enabled,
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
      toast.success(`Running "${data.name}" — see progress above`);
      onRanScan?.();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Cannot run — another scan is active?");
    } finally {
      setBusy((b) => ({ ...b, [id]: false }));
    }
  }

  return (
    // Dark lavender panel per user brief. Text = black. Inner boxes = magenta.
    <div
      className="rounded-card p-6 border border-lavender-deep shadow-sm"
      style={{ background: "linear-gradient(135deg, #B39DDB 0%, #9575CD 100%)" }}
      data-testid="schedules-panel"
    >
      <div className="flex items-center justify-between mb-5">
        <div>
          <Label>schedules</Label>
          <div className="font-sans text-2xl font-semibold text-black mt-1">Automated daily scans</div>
          <div className="text-xs text-black/70 mt-1">
            Fires at the chosen IST time every day. You can also hit <span className="font-semibold">run now</span> anytime.
          </div>
        </div>
        <Button size="sm" variant="magenta" onClick={openCreate} data-testid="new-schedule-btn">
          <Plus className="h-3.5 w-3.5" /> new schedule
        </Button>
      </div>

      {schedules.length === 0 ? (
        <div className="text-sm text-black/70 border border-dashed border-black/25 rounded-xl p-5 bg-white/10">
          No schedules yet. Create one to run scans automatically every day.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {schedules.map((s) => (
            <div
              key={s.id}
              className={cn(
                "border-2 rounded-xl p-3.5 flex flex-col gap-2 transition-all duration-150 shadow-sm",
                s.enabled
                  ? "bg-magenta text-black border-magenta-deep"
                  : "bg-magenta-soft text-black/70 border-magenta-soft opacity-90",
              )}
              data-testid={`schedule-item-${s.id}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0 text-black">
                  <div className="flex items-center gap-2">
                    <Clock className="h-3.5 w-3.5 shrink-0" />
                    <div className="text-sm font-bold truncate">{s.name}</div>
                  </div>
                  <div className="text-[11px] font-mono text-black/80 mt-0.5">
                    {s.source} · daily {s.time_ist} IST · last {s.days_back}d ·{" "}
                    {s.enabled ? "active" : "paused"}
                  </div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <button
                    onClick={() => toggleEnabled(s)}
                    title={s.enabled ? "Pause" : "Enable"}
                    className="h-7 w-7 rounded-full bg-white/25 hover:bg-white/50 text-black flex items-center justify-center transition-colors"
                    data-testid={`schedule-toggle-${s.id}`}
                  >
                    <Power className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => openEdit(s)}
                    title="Edit"
                    className="h-7 w-7 rounded-full bg-white/25 hover:bg-white/50 text-black flex items-center justify-center transition-colors"
                    data-testid={`schedule-edit-${s.id}`}
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => del(s.id)}
                    title="Delete"
                    className="h-7 w-7 rounded-full bg-white/25 hover:bg-white text-black flex items-center justify-center transition-colors"
                    data-testid={`schedule-delete-${s.id}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
              <div className="flex flex-wrap gap-1">
                {(s.keywords || []).slice(0, 6).map((k) => (
                  <span key={k} className="px-2 py-0.5 rounded-pill bg-white/40 text-black font-mono text-[11px]">
                    {k}
                  </span>
                ))}
                {s.keywords && s.keywords.length > 6 && (
                  <span className="px-2 py-0.5 rounded-pill bg-white/40 text-black font-mono text-[11px]">
                    +{s.keywords.length - 6}
                  </span>
                )}
              </div>
              <div className="flex items-center justify-between mt-1">
                <div className="text-[11px] font-mono text-black/80">
                  next: <span className="font-semibold text-black">{formatIST(s.next_run_at)}</span>
                  {s.last_run_at && (<> · last: <span className="text-black">{formatIST(s.last_run_at)}</span></>)}
                </div>
                <Button
                  size="sm"
                  variant="pastelGreen"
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
            <DialogTitle>{editing?.id ? "Edit schedule" : "New schedule"}</DialogTitle>
            <DialogDescription>
              Runs once a day at the chosen IST time. Window = last N days ending today.
            </DialogDescription>
          </DialogHeader>
          {editing && (
            <div className="flex flex-col gap-3">
              <label className="flex flex-col gap-1.5">
                <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light">name</span>
                <Input autoFocus value={editing.form.name}
                  onChange={(e) => setEditing((s) => ({ ...s, form: { ...s.form, name: e.target.value } }))}
                  placeholder="Daily warrant / preferential scan"
                  data-testid="schedule-name-input" />
              </label>
              <div className="grid grid-cols-3 gap-3">
                <label className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light">source</span>
                  <select
                    className="h-10 rounded-md bg-olive text-white border border-olive-deep px-2 text-sm focus:outline-none focus:ring-2 focus:ring-olive-light/70"
                    value={editing.form.source}
                    onChange={(e) => setEditing((s) => ({ ...s, form: { ...s.form, source: e.target.value } }))}
                    data-testid="schedule-source-select"
                  >
                    <option value="BSE">BSE filings</option>
                    <option value="NSE_INSIDER">NSE insider</option>
                  </select>
                </label>
                <label className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light">time (IST)</span>
                  <Input type="time" value={editing.form.time_ist}
                    onChange={(e) => setEditing((s) => ({ ...s, form: { ...s.form, time_ist: e.target.value } }))}
                    data-testid="schedule-time-input" />
                </label>
                <label className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light">days back</span>
                  <Input type="number" min="1" max="30"
                    value={editing.form.days_back}
                    onChange={(e) => setEditing((s) => ({ ...s, form: { ...s.form, days_back: Number(e.target.value) } }))}
                    data-testid="schedule-daysback-input" />
                </label>
              </div>
              <label className="flex flex-col gap-1.5">
                <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light">keywords</span>
                <textarea
                  className="min-h-[80px] w-full rounded-md bg-olive text-white border border-olive-deep p-3 text-sm focus:outline-none focus:ring-2 focus:ring-olive-light/70"
                  value={editing.form.keywords}
                  onChange={(e) => setEditing((s) => ({ ...s, form: { ...s.form, keywords: e.target.value } }))}
                  data-testid="schedule-keywords-input"
                />
              </label>
              {watchlists?.length > 0 && (
                <div className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light">
                    highlight watchlists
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
                            "px-3 h-8 rounded-pill border text-xs font-semibold transition-colors duration-150",
                            on
                              ? "bg-magenta text-white border-magenta-deep"
                              : "bg-white text-olive border-green-border hover:bg-green-soft",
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
                <label className="flex items-center gap-2 h-10 border border-olive-deep rounded-md bg-olive text-white px-3">
                  <Checkbox
                    checked={editing.form.scan_pdf_content}
                    onCheckedChange={(v) => setEditing((s) => ({ ...s, form: { ...s.form, scan_pdf_content: !!v } }))}
                    className="border-white/60 data-[state=checked]:bg-white data-[state=checked]:text-olive"
                    data-testid="schedule-pdf-checkbox"
                  />
                  <span className="text-xs">deep PDF scan</span>
                </label>
                <label className="flex items-center gap-2 h-10 border border-olive-deep rounded-md bg-olive text-white px-3">
                  <Checkbox
                    checked={editing.form.enabled}
                    onCheckedChange={(v) => setEditing((s) => ({ ...s, form: { ...s.form, enabled: !!v } }))}
                    className="border-white/60 data-[state=checked]:bg-white data-[state=checked]:text-olive"
                    data-testid="schedule-enabled-checkbox"
                  />
                  <span className="text-xs">enabled</span>
                </label>
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
                <Button onClick={save} data-testid="schedule-save-btn">Save</Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
