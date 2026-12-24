export interface Token {
  customer: number;
  expires: number; // seconds since 1970
}

/**
 * Reads what is inside a sign-in token: three parts with dots between them, and the middle one is JSON.
 * Only the API can tell whether a token is genuine. The page uses it to greet the customer and to know the time left.
 */
export function readToken(token: string): Token | null {
  try {
    const middle = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const data = JSON.parse(atob(middle));
    return typeof data.customer === "number" && typeof data.expires === "number" ? data : null;
  } catch {
    return null; // not a token: the customer has to sign in again
  }
}

/** Is the token too old at this moment? The clock of the customer may be a minute slow. */
export function isExpired(token: Token, now: Date): boolean {
  return now.getTime() / 1000 > token.expires - 60;
}
