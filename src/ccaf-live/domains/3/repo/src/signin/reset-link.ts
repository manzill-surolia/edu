const ONE_HOUR = 60 * 60 * 1000;

/** The code in a link such as /new-password?code=8f3a...&sent=1767225600000, or null when the link is broken. */
export function codeFrom(link: string): string | null {
  const code = new URL(link, "https://quillgate.example").searchParams.get("code");
  return code && /^[0-9a-f]{32}$/.test(code) ? code : null;
}

/** A link for a new password works for one hour. The API checks this too. */
export function linkWorks(link: string, now: Date): boolean {
  const sent = Number(new URL(link, "https://quillgate.example").searchParams.get("sent"));
  return sent > 0 && now.getTime() - sent < ONE_HOUR;
}
