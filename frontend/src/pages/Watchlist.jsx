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

  useEffect(() => {
    load();
  }, [load]);

  const active = lists.find((l) => l.id === activeId);

  async function createList() {
    const name = newListName.trim();
    if (!name) {
      toast.error("Watchlist name is required");
      return;
    }
    const { data } = await api.post("/watchlists", { name });
    setNewListName("");
    setCreating(false);
    await load();
    setActiveId(data.id);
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
    if (!bse && !nse) {
      toast.error("Fill at least the BSE scrip code or the NSE symbol.");
      return;
    }
    if (!companyName.trim()) {
      toast.error("Company name is required");
      return;
    }
    await api.post(`/watchlists/${activeId}/companies`, {
      name: companyName.trim(),
      bse_code: bse || null,
      nse_symbol: nse || null,
    });
    setCompanyName("");
    setBseCode("");
    setNseSymbol("");
    setAdding(false);
    await load();
    toast.success("Company added");
  }

  async function removeCompany(idx) {
    await api.delete(`/watchlists/${activeId}/companies/${idx}`);
    await load();
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[320px_minmax(0,1fr)] gap-6">
      <Card>
        <div className="flex items-center justify-between mb-4">
          <div className="text-xs font-mono uppercase tracking-[0.15em] text-zinc-500">
            watchlists
          </div>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => setCreating(true)}
            data-testid="new-watchlist-btn"
          >
            <Plus className="h-3.5 w-3.5" /> new
          </Button>
        </div>
        {lists.length === 0 && (
          <div className="text-sm text-zinc-500">
            Create a watchlist to keep an eye on companies you care about. When a
            scan flags one of them, it&apos;ll be highlighted.
          </div>
        )}
        <div className="flex flex-col gap-1.5">
          {lists.map((l) => {
            const on = l.id === activeId;
            return (
              <div
                key={l.id}
                role="button"
                tabIndex={0}
                onClick={() => setActiveId(l.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setActiveId(l.id);
                  }
                }}
                className={
                  "flex items-center justify-between gap-2 px-3 h-10 rounded-sm border text-sm transition-colors duration-150 cursor-pointer focus:outline-none focus:ring-1 focus:ring-zinc-400 " +
                  (on
                    ? "bg-zinc-900 border-zinc-700 text-white"
                    : "border-zinc-800 text-zinc-300 hover:bg-zinc-900 hover:text-white")
                }
                data-testid={`watchlist-item-${l.id}`}
              >
                <span className="flex items-center gap-2 min-w-0">
                  <BookMarked className="h-4 w-4 text-yellow-400 shrink-0" />
                  <span className="truncate">{l.name}</span>
                </span>
                <span className="flex items-center gap-2">
                  <span className="font-mono text-[11px] text-zinc-500">
                    {(l.companies || []).length}
                  </span>
                  <button
                    className="text-zinc-500 hover:text-red-400 transition-colors"
                    onClick={(e) => {
                      e.stopPropagation();
                      deleteList(l.id);
                    }}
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
            <div className="flex items-center justify-between mb-4">
              <div>
                <div className="text-xs font-mono uppercase tracking-[0.15em] text-zinc-500">
                  watchlist
                </div>
                <div className="text-lg font-medium tracking-tight">
                  {active.name}
                </div>
              </div>
              <Button
                onClick={() => setAdding(true)}
                data-testid="add-company-btn"
              >
                <Plus className="h-4 w-4" /> add company
              </Button>
            </div>
            {(active.companies || []).length === 0 && (
              <div className="text-sm text-zinc-500">
                No companies yet. Add one using the button above.
              </div>
            )}
            <div className="overflow-hidden border border-zinc-800 rounded-sm">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500 bg-zinc-950">
                    <th className="text-left px-3 py-2 font-normal">Company</th>
                    <th className="text-left px-3 py-2 font-normal">BSE code</th>
                    <th className="text-left px-3 py-2 font-normal">NSE symbol</th>
                    <th className="text-right px-3 py-2 font-normal">·</th>
                  </tr>
                </thead>
                <tbody className="font-mono">
                  {(active.companies || []).map((c, i) => (
                    <tr
                      key={i}
                      className="border-t border-zinc-800 hover:bg-zinc-900/40 transition-colors duration-150"
                      data-testid={`company-row-${i}`}
                    >
                      <td className="px-3 py-2 font-sans">{c.name}</td>
                      <td className="px-3 py-2">
                        {c.bse_code ? <Badge>{c.bse_code}</Badge> : <span className="text-zinc-600">—</span>}
                      </td>
                      <td className="px-3 py-2">
                        {c.nse_symbol ? <Badge>{c.nse_symbol}</Badge> : <span className="text-zinc-600">—</span>}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          onClick={() => removeCompany(i)}
                          className="text-zinc-500 hover:text-red-400 transition-colors"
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
          </>
        ) : (
          <div className="text-sm text-zinc-500">
            Select or create a watchlist to begin.
          </div>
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
            placeholder="e.g. Small-cap warrant candidates"
            value={newListName}
            onChange={(e) => setNewListName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && createList()}
            data-testid="new-watchlist-name-input"
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setCreating(false)}>
              Cancel
            </Button>
            <Button onClick={createList} data-testid="new-watchlist-save-btn">
              Create
            </Button>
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
              <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                company name
              </span>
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
                <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                  BSE scrip code
                </span>
                <Input
                  placeholder="500183"
                  value={bseCode}
                  onChange={(e) => setBseCode(e.target.value)}
                  data-testid="add-company-bse-input"
                />
              </label>
              <label className="flex flex-col gap-1.5">
                <span className="text-[11px] font-mono uppercase tracking-[0.15em] text-zinc-500">
                  NSE symbol
                </span>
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
            <Button variant="secondary" onClick={() => setAdding(false)}>
              Cancel
            </Button>
            <Button onClick={addCompany} data-testid="add-company-save-btn">
              Add
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
