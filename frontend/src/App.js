import React, { useState } from "react";
import {
  BrowserRouter,
  Routes,
  Route,
  Navigate,
  useLocation,
} from "react-router-dom";
import { Toaster } from "sonner";
import { AuthProvider, useAuth } from "./lib/auth";
import Landing from "./pages/Landing";
import AuthCallback from "./pages/AuthCallback";
import Dashboard from "./pages/Dashboard";

function Router() {
  const location = useLocation();
  // Detect session_id in URL fragment synchronously (any route)
  if (location.hash?.includes("session_id=")) {
    return <AuthCallback />;
  }
  return (
    <Routes>
      <Route path="/" element={<PublicOrDashboard />} />
      <Route path="/dashboard" element={<Protected><Dashboard /></Protected>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

function PublicOrDashboard() {
  const { user, loading } = useAuth();
  if (loading) return <SplashLoader />;
  return user ? <Navigate to="/dashboard" replace /> : <Landing />;
}

function Protected({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <SplashLoader />;
  if (!user) return <Navigate to="/" replace />;
  return children;
}

function SplashLoader() {
  return (
    <div className="min-h-screen w-full flex items-center justify-center bg-white text-olive">
      <div className="font-display uppercase text-2xl tracking-[0.15em]">…</div>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Toaster
          theme="light"
          position="top-right"
          toastOptions={{
            style: {
              background: "#FFFFFF",
              border: "1px solid #8FCF8F",
              color: "#141414",
              borderRadius: "12px",
              fontFamily: "Inter, sans-serif",
            },
          }}
        />
        <Router />
      </BrowserRouter>
    </AuthProvider>
  );
}
