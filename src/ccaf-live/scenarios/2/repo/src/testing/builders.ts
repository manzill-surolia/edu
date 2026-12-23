import type { Parcel } from "../web/ParcelCard";

export function aParcel(changes: Partial<Parcel> = {}): Parcel {
  return { id: "PX-1001", status: "out_for_delivery", deliverOn: "2026-12-18T00:00:00Z", ...changes };
}

export function aRequest(body: object) {
  return { body, header: (name: string) => (name === "x-request-id" ? "req-1" : undefined) };
}

export function aResponse() {
  const sent: { status: number; body?: unknown } = { status: 200 };
  const res = {
    sent,
    status: (code: number) => { sent.status = code; return res; },
    json: (body: unknown) => { sent.body = body; return res; }
  };
  return res;
}
