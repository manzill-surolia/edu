import { FormEvent, useState } from "react";

interface AddressFormProps {
  onDone: (postcode: string) => void;
}

/** Asks where the parcel goes. The next step of the checkout gets the postcode only when it has five digits. */
export function AddressForm({ onDone }: AddressFormProps) {
  const [postcode, setPostcode] = useState("");
  const [problem, setProblem] = useState("");

  function send(event: FormEvent) {
    event.preventDefault();
    if (!/^\d{5}$/.test(postcode.trim())) {
      setProblem("A postcode has five digits. Please check yours.");
      return;
    }
    setProblem("");
    onDone(postcode.trim());
  }

  return (
    <form onSubmit={send}>
      <label>
        Postcode
        <input value={postcode} onChange={(event) => setPostcode(event.target.value)} />
      </label>
      <button>Go on to payment</button>
      {problem && <p role="alert">{problem}</p>}
    </form>
  );
}
