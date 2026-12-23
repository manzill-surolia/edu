import request from "request";

// Tells a partner's system about a parcel. The address comes from the partner's settings.
export function forward(event: object, target: string): void {
  request.post(target, { json: event }).on("error", () => forward(event, target)); // retries for ever
}
