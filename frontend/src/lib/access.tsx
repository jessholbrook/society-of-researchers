"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { Loader2 } from "lucide-react";
import { UNAUTHORIZED_EVENT, authFetch, clearPassword } from "./auth";
import { SignIn } from "@/components/ui/SignIn";
import { Button } from "@/components/ui/button";

interface Access {
  /** False for visitors, who can only read published projects. */
  canEdit: boolean;
  signIn: () => void;
}

const AccessContext = createContext<Access | null>(null);

export function useAccess(): Access {
  const value = useContext(AccessContext);
  if (!value) throw new Error("useAccess must be used inside AccessProvider");
  return value;
}

/** Forget the password and go somewhere a visitor is allowed to be. */
export function browseAsVisitor() {
  clearPassword();
  window.location.assign("/");
}

type State = "checking" | "owner" | "visitor" | "signing-in" | "unreachable";

/**
 * Finds out whether this browser may edit, and shows the sign-in screen when
 * it's needed. This only decides what to show; the server enforces it.
 */
export function AccessProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [state, setState] = useState<State>("checking");
  const signIn = useCallback(() => setState("signing-in"), []);

  useEffect(() => {
    // The server refused something: a wrong password, or a private project.
    window.addEventListener(UNAUTHORIZED_EVENT, signIn);
    authFetch("/api/session")
      .then(async (res) => {
        if (res.status === 401) return; // the event above handles it
        if (!res.ok) throw new Error();
        setState((await res.json()).can_edit ? "owner" : "visitor");
      })
      .catch(() => setState("unreachable"));
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, signIn);
  }, [signIn]);

  if (state === "checking") {
    return (
      <p className="flex min-h-screen items-center justify-center gap-3 text-sm text-muted-foreground">
        <Loader2 className="size-5 animate-spin" />
        Loading…
      </p>
    );
  }
  if (state === "unreachable") {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-6">
        <p role="alert" className="text-sm">
          Couldn&apos;t reach the server.
        </p>
        <Button variant="outline" onClick={() => window.location.reload()}>
          Try again
        </Button>
      </main>
    );
  }
  if (state === "signing-in" || (state === "visitor" && pathname === "/projects/new")) {
    return <SignIn onSignedIn={() => setState("owner")} />;
  }
  return (
    <AccessContext.Provider value={{ canEdit: state === "owner", signIn }}>
      {children}
    </AccessContext.Provider>
  );
}
