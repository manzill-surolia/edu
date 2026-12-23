import request from "request";

export function getJson(url: string): Promise<unknown> {
  return new Promise((resolve, reject) => {
    request({ url, json: true, timeout: 5000 }, (err, _res, body) => (err ? reject(err) : resolve(body)));
  });
}
