import React, { useState } from "react";
import { Toaster } from "sonner";
import { Terminal, ListChecks, Radar, BookMarked } from "lucide-react";
import { cn } from "./lib/utils";
import Scans from "./pages/Scans";
import Watchlist from "./pages/Watchlist";
import Results from "./pages/Results";

const TABS = [
  { id: "scans", label: "Scans", icon: Radar },
  { id: "watchlist", label: "Watchlist", icon: BookMarked },
  { id: "results", label: "Results", icon: ListChecks },
];

export default function App() {
  const [tab, setTab] = useState("scans");
  const [refreshResults, setRefreshResults] = useState(0);

  return (
    <div className="min-h-screen bg-base text-white">
      <Toaster
        theme="dark"
        position="top-right"
        toastOptions={{
          style: {
            background: "#121214",
            border: "1px solid #27272A",
            color: "#fff",
            borderRadius: "3px",
            fontFamily: '"IBM Plex Sans", sans-serif',
          },
        }}
      />
      <header className="border-b border-zinc-800 bg-[#0B0B0D]">
        <div className="w-full max-w-screen-2xl mx-auto px-4 md:px-8 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Terminal className="h-5 w-5 text-emerald-400" />
            <div>
              <div className="text-sm font-mono uppercase tracking-[0.18em] text-zinc-400">
                filings-scanner
              </div>
              <div className="text-lg font-semibold tracking-tight">
                BSE / NSE Insider · Corporate Filings Radar
              </div>
            </div>
          </div>
          <nav className="flex items-center gap-1" data-testid="main-nav">
            {TABS.map((t) => {
              const Icon = t.icon;
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  data-testid={`nav-tab-${t.id}`}
                  onClick={() => setTab(t.id)}
                  className={cn(
                    "px-3 h-9 flex items-center gap-2 rounded-sm text-sm font-mono uppercase tracking-[0.1em]",
                    "border transition-colors duration-150",
                    active
                      ? "bg-zinc-900 border-zinc-700 text-white"
                      : "border-transparent text-zinc-500 hover:bg-zinc-900 hover:text-white",
                  )}
                >
                  <Icon className="h-4 w-4" />
                  {t.label}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="w-full max-w-screen-2xl mx-auto px-4 md:px-8 py-8">
        {tab === "scans" && (
          <Scans onScanComplete={() => setRefreshResults((v) => v + 1)} />
        )}
        {tab === "watchlist" && <Watchlist />}
        {tab === "results" && <Results refreshKey={refreshResults} />}
      </main>

      <footer className="border-t border-zinc-800 mt-16">
        <div className="w-full max-w-screen-2xl mx-auto px-4 md:px-8 py-3 flex items-center justify-between text-[11px] font-mono text-zinc-500 uppercase tracking-[0.15em]">
          <span>local · single-user · v0.1</span>
          <span>runtime: python 3.11 · react 18</span>
        </div>
      </footer>
    </div>
  );
}
