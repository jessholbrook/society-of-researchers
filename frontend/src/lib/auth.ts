const STORAGE_KEY = "sor-password";
export const UNAUTHORIZED_EVENT = "sor:unauthorized";
export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

export function setPassword(password: string) {
  localStorage.setItem(STORAGE_KEY, password);
}

export function clearPassword() {
  localStorage.removeItem(STORAGE_KEY);
}

export function hasPassword(): boolean {
  return localStorage.getItem(STORAGE_KEY) !== null;
}

/**
 * fetch() against the backend with the shared password attached. A 401 tells
 * AccessProvider to show the sign-in screen.
 */
export async function authFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const password = localStorage.getItem(STORAGE_KEY);
  if (password) headers.set("Authorization", `Bearer ${password}`);
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (res.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  return res;
}
