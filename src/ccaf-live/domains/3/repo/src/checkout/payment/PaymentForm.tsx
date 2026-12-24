import { FormEvent, useState } from "react";
import { checkCard } from "./card";
import { takeGiftCard } from "./gift-card";
import { checkPostcode } from "./postcode";
import { problem } from "./problem";
import { state } from "./state";

interface PaymentFormProps {
  totalCents: number;
  giftCardCents: number;
  onPay: () => void;
}

/** Asks for the card. The order of the checks matters: each one uses what the one before has written into `state`. */
export function PaymentForm({ totalCents, giftCardCents, onPay }: PaymentFormProps) {
  const [card, setCard] = useState("");
  const [postcode, setPostcode] = useState("");
  const [message, setMessage] = useState("");

  function send(event: FormEvent) {
    event.preventDefault();
    state.openCents = totalCents;
    checkCard(card);
    checkPostcode(postcode);
    takeGiftCard(giftCardCents);
    setMessage(problem());
    if (!problem()) {
      onPay();
    }
  }

  return (
    <form onSubmit={send}>
      <label>
        Card number
        <input value={card} onChange={(event) => setCard(event.target.value)} />
      </label>
      <label>
        Postcode
        <input value={postcode} onChange={(event) => setPostcode(event.target.value)} />
      </label>
      <button>Pay</button>
      {message && <p role="alert">{message}</p>}
    </form>
  );
}
