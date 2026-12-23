import request from "request";

export function track(parcelId: string, done: (err: Error | null, body?: unknown) => void): void {
  request.get(`https://carrier.example.com/v1/parcels/${parcelId}`, { json: true }, (err, _res, body) => done(err, body));
}
