"use client";

import { useState, useCallback } from "react";
import { Sidebar } from "./Sidebar";
import { MobileHeader } from "./MobileHeader";
import { AccessProvider } from "@/lib/access";

export function LayoutShell({ children }: { children: React.ReactNode }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const handleClose = useCallback(() => setSidebarOpen(false), []);
  const handleToggle = useCallback(() => setSidebarOpen((prev) => !prev), []);

  return (
    <AccessProvider>
      <div className="flex min-h-screen bg-background">
        <Sidebar isOpen={sidebarOpen} onClose={handleClose} />
        <main className="min-w-0 flex-1 lg:ml-60 min-h-screen">
          <MobileHeader menuOpen={sidebarOpen} onMenuToggle={handleToggle} />
          {children}
        </main>
      </div>
    </AccessProvider>
  );
}
