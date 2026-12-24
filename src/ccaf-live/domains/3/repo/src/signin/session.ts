import { isExpired, readToken, Token } from "./token";

const KEY = "quillgate-session";

/** Keeps the token until the customer signs out, or only until the tab is closed. */
export function keepSession(token: string, stay: boolean): void {
  endSession(); // never two tokens at the same time
  (stay ? localStorage : sessionStorage).setItem(KEY, token);
}

/** The token of the customer who is signed in now, or null. */
export function currentSession(now: Date): Token | null {
  const token = readToken(localStorage.getItem(KEY) ?? sessionStorage.getItem(KEY) ?? "");
  return token && !isExpired(token, now) ? token : null;
}

/** Forgets the customer on this computer, in both places where a token can be. */
export function endSession(): void {
  localStorage.removeItem(KEY);
  sessionStorage.removeItem(KEY);
}
