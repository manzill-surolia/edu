/** Asks the API to put one copy of a book into the customer's basket. Any answer but 2xx is an error. */
export async function addToBasket(isbn: string): Promise<void> {
  const response = await fetch("/api/basket", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ isbn, copies: 1 }),
  });
  if (!response.ok) {
    throw new Error(`basket: the API answered ${response.status}`);
  }
}
