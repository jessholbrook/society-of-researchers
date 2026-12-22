"use client";

import { useState } from "react";
import { browseAsVisitor } from "@/lib/access";
import { authFetch, clearPassword, setPassword } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function SignIn({ onSignedIn }: { onSignedIn: () => void }) {
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setChecking(true);
    setError(null);
    try {
      setPassword(value);
      const res = await authFetch("/api/session");
      if (res.ok) return onSignedIn();
      clearPassword();
      setError(
        res.status === 401
          ? "That password isn't right."
          : `The server returned an error (${res.status}). Try again.`
      );
    } catch {
      clearPassword();
      setError("Couldn't reach the server. Try again.");
    }
    setChecking(false);
  }

  return (
    <main className="min-h-screen flex items-center justify-center p-6 bg-background">
      <form onSubmit={handleSubmit} className="w-full max-w-sm space-y-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Society of Researchers</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            You need the password to see private projects or change anything.
          </p>
        </div>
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
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" size="lg" disabled={!value || checking}>
            {checking ? "Checking…" : "Sign in"}
          </Button>
          <Button type="button" size="lg" variant="ghost" onClick={browseAsVisitor}>
            See public projects
          </Button>
        </div>
      </form>
    </main>
  );
}
