"use client";

import { useEffect, useState } from "react";
import { UNAUTHORIZED_EVENT, authFetch, setPassword } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

/** Replaces the app with a password prompt whenever the API answers 401. */
export function PasswordGate({ children }: { children: React.ReactNode }) {
  const [locked, setLocked] = useState(false);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    const lock = () => setLocked(true);
    window.addEventListener(UNAUTHORIZED_EVENT, lock);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, lock);
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setChecking(true);
    setError(null);
    try {
      setPassword(value);
      const res = await authFetch("/api/projects");
      if (res.ok) setLocked(false);
      else if (res.status === 401) setError("That password isn't right.");
      else setError(`The server returned an error (${res.status}). Try again.`);
    } catch {
      setError("Couldn't reach the server. Try again.");
    } finally {
      setChecking(false);
    }
  }

  return (
    <>
      {/* Unmounting on lock means everything refetches once unlocked. */}
      {!locked && children}
      {locked && (
        <main className="min-h-screen flex items-center justify-center p-6 bg-background">
          <form onSubmit={handleSubmit} className="w-full max-w-sm space-y-4">
            <h1 className="text-xl font-semibold tracking-tight">Society of Researchers</h1>
            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                autoFocus
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
              {error && (
                <p role="alert" className="text-sm text-destructive">
                  {error}
                </p>
              )}
            </div>
            <Button type="submit" size="lg" disabled={!value || checking}>
              {checking ? "Checking…" : "Continue"}
            </Button>
          </form>
        </main>
      )}
    </>
  );
}
