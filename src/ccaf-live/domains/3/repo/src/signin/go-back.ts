const SHOP = "https://quillgate.example";

/**
 * Where the customer goes after signing in: back to the page they came from. The address comes out of a link, so anybody
 * can write one. It must never lead to another website, so everything that isn't a page of the shop becomes the start page.
 */
export function goBackTo(address: string | null): string {
  try {
    const page = new URL(address ?? "/", SHOP);
    return page.origin === SHOP ? page.href : SHOP;
  } catch {
    return SHOP;
  }
}
