import { endSession, keepSession } from "./session";
import { Token } from "./token";

const FIVE_MINUTES = 5 * 60;

/** Ask for a new token shortly before the old one ends, so that nobody loses a full basket. */
export function needsRefresh(token: Token, now: Date): boolean {
  return token.expires - now.getTime() / 1000 < FIVE_MINUTES;
}

/** Gets a new token. The API says 401 when the customer has signed out somewhere else: then it ends here too. */
export async function refreshSession(stay: boolean): Promise<boolean> {
  const response = await fetch("/api/session", { method: "POST" });
  if (response.status === 401) {
    endSession();
    return false;
  }
  if (!response.ok) {
    throw new Error(`refresh: the API answered ${response.status}`);
  }
  keepSession((await response.json()).token, stay);
  return true;
}
