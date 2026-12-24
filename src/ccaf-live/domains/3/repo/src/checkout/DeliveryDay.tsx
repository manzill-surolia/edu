import { FormEvent, useState } from "react";

interface DeliveryDayProps {
  onDone: (line: string) => void;
}

/** "Wednesday 23 December": the line for the summary of the order. */
export function deliveryText(day: string): string {
  const form = new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });
  return form.format(new Date(day));
}

/** Asks on which day the parcel should come. A customer who doesn't mind leaves the field empty. */
export function DeliveryDay({ onDone }: DeliveryDayProps) {
  const [day, setDay] = useState("");

  function send(event: FormEvent) {
    event.preventDefault();
    onDone(deliveryText(day));
  }

  return (
    <form onSubmit={send}>
      <label>
        Delivery day
        <input type="date" value={day} onChange={(event) => setDay(event.target.value)} />
      </label>
      <button>Go on to payment</button>
    </form>
  );
}
