import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2, BookMarked, X } from "lucide-react";
import { api } from "../lib/api";
import { Card } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Badge } from "../components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "../components/ui/dialog";
import { cn } from "../lib/utils";

const Label = ({ children }) => (
  <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light">
    {children}
  </span>
);

export default function Watchlist() {
  const [lists, setLists] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [newListName, setNewListName] = useState("");
  const [creating, setCreating] = useState(false);
  const [adding, setAdding] = useState(false);
  const [companyName, setCompanyName] = useState("");
  const [bseCode, setBseCode] = useState("");
  const [nseSymbol, setNseSymbol] = useState("");

  const load = useCallback(async () => {
    const { data } = await api.get("/watchlists");
    setLists(data);
    if (data.length && !activeId) setActiveId(data[0].id);
  }, [activeId]);

  useEffect(() => { load(); }, [load]);

  const active = lists.find((l) => l.id === activeId);

  async function createList() {
    const name = newListName.trim();
    if (!name) return toast.error("Watchlist name is required");
    const { data } = await api.post("/watchlists", { name });
    setNewListName(""); setCreating(false);
    await load(); setActiveId(data.id);
    toast.success(`Watchlist "${name}" created`);
  }

  async function deleteList(id) {
    if (!window.confirm("Delete this watchlist?")) return;
    await api.delete(`/watchlists/${id}`);
    if (activeId === id) setActiveId(null);
    await load();
  }

  async function addCompany() {
    const bse = bseCode.trim();
    const nse = nseSymbol.trim().toUpperCase();
    if (!bse && !nse) return toast.error("Fill at least the BSE scrip code or the NSE symbol.");
    if (!companyName.trim()) return toast.error("Company name is required");
    await api.post(`/watchlists/${activeId}/companies`, {
      name: companyName.trim(), bse_code: bse || null, nse_symbol: nse || null,
    });
    setCompanyName(""); setBseCode(""); setNseSymbol(""); setAdding(false);
    await load(); toast.success("Company added");
  }

  async function removeCompany(idx) {
    await api.delete(`/watchlists/${activeId}/companies/${idx}`);
    await load();
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[340px_minmax(0,1fr)] gap-6">
      <Card>
        <div className="flex items-center justify-between mb-4">
          <Label>watchlists</Label>
          <Button size="sm" variant="olive" onClick={() => setCreating(true)} data-testid="new-watchlist-btn">
            <Plus className="h-3.5 w-3.5" /> new
          </Button>
        </div>
        {lists.length === 0 && (
          <p className="text-sm text-olive">
            Create a watchlist to keep an eye on companies you care about. When a
            scan flags one, it gets a magenta highlight in Results and a separate
            3-month deep-dive PDF.
          </p>
        )}
        <div className="flex flex-col gap-2">
          {lists.map((l) => {
            const on = l.id === activeId;
            return (
              <div
                key={l.id}
                role="button"
                tabIndex={0}
                onClick={() => setActiveId(l.id)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setActiveId(l.id); } }}
                className={cn(
                  "flex items-center justify-between gap-2 px-3 h-11 rounded-pill border cursor-pointer transition-colors duration-150",
                  on
                    ? "bg-green text-ink border-green-border shadow-sm"
                    : "bg-white text-olive border-green-border/60 hover:bg-green-soft",
                )}
                data-testid={`watchlist-item-${l.id}`}
              >
                <span className="flex items-center gap-2 min-w-0">
                  <BookMarked className="h-4 w-4 text-magenta shrink-0" />
                  <span className="truncate font-medium">{l.name}</span>
                </span>
                <span className="flex items-center gap-2">
                  <span className="font-mono text-[11px] text-olive-light">
                    {(l.companies || []).length}
                  </span>
                  <button
                    onClick={(e) => { e.stopPropagation(); deleteList(l.id); }}
                    className="text-olive-light hover:text-magenta-deep transition-colors"
                    title="Delete watchlist"
                    data-testid={`watchlist-delete-${l.id}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </span>
              </div>
            );
          })}
        </div>
      </Card>

      <Card>
        {active ? (
          <>
            <div className="flex items-start justify-between mb-4">
              <div>
                <Label>watchlist</Label>
                <div className="font-sans text-2xl font-semibold text-ink mt-1">{active.name}</div>
              </div>
              <Button onClick={() => setAdding(true)} variant="olive" data-testid="add-company-btn">
                <Plus className="h-4 w-4" /> add company
              </Button>
            </div>
            {(active.companies || []).length === 0 && (
              <p className="text-sm text-olive">
                No companies yet. Add one via the button above.
              </p>
            )}
            {(active.companies || []).length > 0 && (
              <div className="overflow-hidden border border-green-border rounded-xl bg-white">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-[11px] font-mono uppercase tracking-[0.18em] text-olive-light bg-green-soft/60">
                      <th className="text-left px-3 py-2.5 font-normal">Company</th>
                      <th className="text-left px-3 py-2.5 font-normal">BSE code</th>
                      <th className="text-left px-3 py-2.5 font-normal">NSE symbol</th>
                      <th className="text-right px-3 py-2.5 font-normal">·</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(active.companies || []).map((c, i) => (
                      <tr
                        key={i}
                        className="border-t border-green-border/60 hover:bg-green-soft/40 transition-colors"
                        data-testid={`company-row-${i}`}
                      >
                        <td className="px-3 py-2.5 font-medium text-ink">{c.name}</td>
                        <td className="px-3 py-2.5">
                          {c.bse_code ? <Badge variant="olive">{c.bse_code}</Badge> : <span className="text-olive-light">—</span>}
                        </td>
                        <td className="px-3 py-2.5">
                          {c.nse_symbol ? <Badge variant="olive">{c.nse_symbol}</Badge> : <span className="text-olive-light">—</span>}
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <button
                            onClick={() => removeCompany(i)}
                            className="text-olive-light hover:text-magenta-deep transition-colors"
                            title="Remove"
                            data-testid={`company-remove-${i}`}
                          >
                            <X className="h-4 w-4" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        ) : (
          <p className="text-sm text-olive">
            Select or create a watchlist to begin.
          </p>
        )}
      </Card>

      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New watchlist</DialogTitle>
            <DialogDescription>Give it a memorable name.</DialogDescription>
          </DialogHeader>
          <Input
            autoFocus
            placeholder="e.g. Warrant plays"
            value={newListName}
            onChange={(e) => setNewListName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && createList()}
            data-testid="new-watchlist-name-input"
          />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setCreating(false)}>Cancel</Button>
            <Button onClick={createList} data-testid="new-watchlist-save-btn">Create</Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={adding} onOpenChange={setAdding}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Add company</DialogTitle>
            <DialogDescription>
              Provide at least one of the two codes. Both are ideal so we can
              flag matches from either exchange.
            </DialogDescription>
          </DialogHeader>
          <div className="grid grid-cols-1 gap-3">
            <label className="flex flex-col gap-1.5">
              <Label>company name</Label>
              <Input
                autoFocus
                placeholder="HFCL Ltd"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                data-testid="add-company-name-input"
              />
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label className="flex flex-col gap-1.5">
                <Label>BSE scrip code</Label>
                <Input
                  placeholder="500183"
                  value={bseCode}
                  onChange={(e) => setBseCode(e.target.value)}
                  data-testid="add-company-bse-input"
                />
              </label>
              <label className="flex flex-col gap-1.5">
                <Label>NSE symbol</Label>
                <Input
                  placeholder="HFCL"
                  value={nseSymbol}
                  onChange={(e) => setNseSymbol(e.target.value)}
                  data-testid="add-company-nse-input"
                />
              </label>
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setAdding(false)}>Cancel</Button>
            <Button onClick={addCompany} data-testid="add-company-save-btn">Add</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
