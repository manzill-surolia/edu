export type LogLine = { level: "info" | "warn" | "error"; event: string; parcelId: string };

// The three fields of docs/log-format.md and nothing else, so an address or phone number can't slip in.
export function logLine({ level, event, parcelId }: LogLine): string {
  return JSON.stringify({ level, event, parcelId });
}
