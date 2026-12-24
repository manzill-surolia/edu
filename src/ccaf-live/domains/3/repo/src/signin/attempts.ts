export interface Attempts {
  wrong: number;
  last: number; // milliseconds since 1970
}

const FREE_TRIES = 5;

/** Counts one more wrong password. After an hour without one, the count starts again. */
export function wrongTry(before: Attempts, now: Date): Attempts {
  const old = now.getTime() - before.last > 60 * 60 * 1000;
  return { wrong: old ? 1 : before.wrong + 1, last: now.getTime() };
}

/** How many seconds the customer has to wait: 0 for the first five tries, then 30, 60, 120, but never over an hour. */
export function secondsToWait(attempts: Attempts, now: Date): number {
  if (attempts.wrong < FREE_TRIES) {
    return 0;
  }
  const wait = Math.min(30 * 2 ** (attempts.wrong - FREE_TRIES), 3600);
  return Math.max(0, Math.ceil(wait - (now.getTime() - attempts.last) / 1000));
}
