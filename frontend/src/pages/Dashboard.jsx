import React, { useState } from "react";
import { LogOut, Radar, BookMarked, ListChecks } from "lucide-react";
import { useAuth } from "../lib/auth";
import { cn } from "../lib/utils";
import Scans from "./Scans";
import Watchlist from "./Watchlist";
import Results from "./Results";

const TABS = [
  { id: "scans", label: "Scans", icon: Radar },
  { id: "watchlist", label: "Watchlist", icon: BookMarked },
  { id: "results", label: "Results", icon: ListChecks },
];

export default function Dashboard() {
  const { user, logout } = useAuth();
  const [tab, setTab] = useState("scans");
  const [refreshResults, setRefreshResults] = useState(0);

  return (
    <div className="min-h-screen bg-white text-ink">
      {/* Header — FinancoLead title always visible */}
      <header className="border-b border-green-border bg-white/90 backdrop-blur sticky top-0 z-30">
        <div className="w-full max-w-screen-2xl mx-auto px-4 md:px-8 py-4 flex items-center gap-4">
          <div className="flex-1 min-w-0">
            <div
              className="font-display font-bold uppercase tracking-[0.05em] text-olive leading-none"
              style={{ fontSize: "clamp(1.6rem, 3vw, 2.4rem)" }}
              data-testid="app-title"
            >
              FinancoLead
            </div>
            <div className="mt-1 font-display font-bold uppercase text-olive-light tracking-[0.15em] text-xs md:text-sm">
              We Value Your Time and Money
            </div>
          </div>

          <nav className="hidden md:flex items-center gap-1.5" data-testid="main-nav">
            {TABS.map((t) => {
              const Icon = t.icon;
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  data-testid={`nav-tab-${t.id}`}
                  onClick={() => setTab(t.id)}
                  className={cn(
                    "px-4 h-10 flex items-center gap-2 rounded-pill text-sm font-semibold",
                    "border transition-all duration-150",
                    active
                      ? "bg-green text-ink border-green-border shadow-sm"
                      : "bg-white text-olive border-transparent hover:bg-green-soft hover:border-green-border/50",
                  )}
                >
                  <Icon className="h-4 w-4" />
                  {t.label}
                </button>
              );
            })}
          </nav>

          <div className="flex items-center gap-2 pl-3 border-l border-green-border/60">
            {user?.picture ? (
              <img
                src={user.picture}
                alt="me"
                className="h-9 w-9 rounded-pill border border-green-border object-cover"
                data-testid="user-avatar"
              />
            ) : (
              <div className="h-9 w-9 rounded-pill bg-olive text-white flex items-center justify-center text-sm font-semibold" data-testid="user-avatar-fallback">
                {(user?.name || user?.email || "?").slice(0, 1).toUpperCase()}
              </div>
            )}
            <button
              onClick={logout}
              title={`Logout ${user?.email || ""}`}
              className="h-9 px-3 rounded-pill border border-green-border text-olive hover:bg-green-soft transition-colors flex items-center gap-1.5"
              data-testid="logout-btn"
            >
              <LogOut className="h-4 w-4" />
              <span className="hidden md:inline text-xs font-semibold uppercase tracking-[0.1em]">
                Logout
              </span>
            </button>
          </div>
        </div>
        {/* Mobile tabs */}
        <div className="md:hidden flex gap-1 px-4 pb-3">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                data-testid={`nav-tab-mobile-${t.id}`}
                className={cn(
                  "flex-1 h-9 flex items-center justify-center gap-1.5 rounded-pill text-xs font-semibold border transition-all duration-150",
                  active
                    ? "bg-green text-ink border-green-border"
                    : "bg-white text-olive border-transparent",
                )}
              >
                <Icon className="h-3.5 w-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>
      </header>

      <main className="w-full max-w-screen-2xl mx-auto px-4 md:px-8 py-8 animate-fadeUp">
        {tab === "scans" && (
          <Scans onScanComplete={() => setRefreshResults((v) => v + 1)} />
        )}
        {tab === "watchlist" && <Watchlist />}
        {tab === "results" && <Results refreshKey={refreshResults} />}
      </main>

      <footer className="border-t border-green-border/60 mt-16">
        <div className="w-full max-w-screen-2xl mx-auto px-4 md:px-8 py-4 flex items-center justify-between text-[11px] font-mono text-olive uppercase tracking-[0.2em]">
          <span>secure · local · single-user</span>
          <span>python 3.11 · react 18 · mongo</span>
        </div>
      </footer>
    </div>
  );
}
