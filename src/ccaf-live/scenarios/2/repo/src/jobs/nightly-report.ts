import request from "request";

export function sendReport(rows: object[], done: (err: Error | null) => void): void {
  request.post("https://reports.example.com/upload", { json: rows }, (err) => done(err));
}
