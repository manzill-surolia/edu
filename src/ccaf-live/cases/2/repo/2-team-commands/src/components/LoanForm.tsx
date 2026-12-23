import { useState, type FormEvent } from "react";

export function LoanForm() {
  const [card, setCard] = useState("");
  const [itemId, setItemId] = useState("");
  const [message, setMessage] = useState("");

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setMessage("Saving...");
    const response = await fetch("/api/loans", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ card, itemId, kind: "book" }),
    });
    const { data, error } = await response.json();
    setMessage(error ?? `Bring it back by ${new Date(data.due).toLocaleDateString()}.`);
  }

  return (
    <form onSubmit={handleSubmit}>
      <input aria-label="Card number" value={card} onChange={(e) => setCard(e.target.value)} />
      <input aria-label="Item number" value={itemId} onChange={(e) => setItemId(e.target.value)} />
      <button>Lend</button>
      <p role="status">{message}</p>
    </form>
  );
}
