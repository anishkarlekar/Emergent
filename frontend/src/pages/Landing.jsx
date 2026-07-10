import React from "react";
import { LogIn } from "lucide-react";

/* REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH */

export default function Landing() {
  function signIn() {
    // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
    const redirectUrl = window.location.origin + "/dashboard";
    window.location.href =
      "https://auth.emergentagent.com/?redirect=" + encodeURIComponent(redirectUrl);
  }

  return (
    <div className="relative min-h-screen w-full overflow-hidden bg-white text-ink">
      {/* Hero background: two hands / suit handshake — very faint */}
      <div
        className="absolute inset-0 bg-handshake bg-cover bg-center"
        style={{ opacity: 0.14, filter: "saturate(0.7) sepia(0.15)" }}
        aria-hidden
      />
      {/* Warm wash — pastel green + soft pink gradients on top */}
      <div
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(ellipse at top left, rgba(184,228,184,0.55) 0%, rgba(255,255,255,0) 55%)," +
            "radial-gradient(ellipse at bottom right, rgba(179,157,219,0.35) 0%, rgba(255,255,255,0) 60%)",
        }}
        aria-hidden
      />

      <div className="relative z-10 flex min-h-screen flex-col">
        {/* Top strip */}
        <header className="flex items-center justify-between px-8 md:px-16 py-6">
          <span className="font-mono text-[11px] tracking-[0.3em] text-olive uppercase">
            f · l
          </span>
          <span className="font-mono text-[11px] tracking-[0.3em] text-olive uppercase">
            corporate filings intelligence
          </span>
        </header>

        {/* Center block */}
        <div className="flex-1 flex flex-col items-center justify-center px-6 text-center animate-fadeUp">
          <h1
            className="font-display font-bold uppercase tracking-[0.05em] text-olive"
            style={{
              fontSize: "clamp(3rem, 10vw, 8rem)",
              lineHeight: 0.95,
              letterSpacing: "0.03em",
            }}
            data-testid="landing-title"
          >
            FinancoLead
          </h1>
          <p
            className="mt-4 font-display font-bold uppercase text-olive-light tracking-[0.15em]"
            style={{ fontSize: "clamp(0.9rem, 1.7vw, 1.35rem)" }}
            data-testid="landing-tagline"
          >
            We Value Your Time and Money
          </p>

          <div className="mt-14">
            <button
              onClick={signIn}
              data-testid="landing-signin-btn"
              className="group inline-flex items-center gap-3 rounded-pill bg-pastel-green
                         px-9 py-4 text-ink font-semibold text-base
                         border border-green-border shadow-md
                         hover:bg-green hover:shadow-lg
                         transition-all duration-200"
            >
              <LogIn className="h-5 w-5 group-hover:translate-x-0.5 transition-transform" />
              Sign in with Google
            </button>
            <p className="mt-4 text-xs font-mono uppercase tracking-[0.2em] text-olive/70">
              secure oauth · single click
            </p>
          </div>
        </div>

        {/* Bottom strip */}
        <footer className="px-8 md:px-16 py-6 flex items-center justify-between font-mono text-[11px] tracking-[0.25em] text-olive uppercase">
          <span>bse · nse insider · warrants · qip · preferential</span>
          <span>local · single-user · v1.0</span>
        </footer>
      </div>
    </div>
  );
}
