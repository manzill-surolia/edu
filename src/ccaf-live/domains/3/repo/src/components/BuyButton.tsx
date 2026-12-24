import { useState } from "react";
import { addToBasket } from "../shared/basket";

interface BuyButtonProps {
  isbn: string;
  title: string;
}

/** Puts one copy of a book into the basket and tells the customer how it went. */
export function BuyButton({ isbn, title }: BuyButtonProps) {
  const [message, setMessage] = useState("");

  async function buy() {
    try {
      await addToBasket(isbn);
      setMessage(`${title} is in your basket.`);
    } catch {
      setMessage(`We could not add ${title}. Please try again.`);
    }
  }

  return (
    <>
      <button onClick={buy}>Buy {title}</button>
      <p role="status">{message}</p>
    </>
  );
}
