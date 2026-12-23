import { theme } from "./theme";

export type Parcel = { id: string; status: keyof typeof theme.status; deliverOn: string };

const WORDS = { held: "Waiting for you", out_for_delivery: "Out for delivery", delivered: "Delivered" };

export function ParcelCard({ parcel }: { parcel: Parcel }) {
  const day = new Date(parcel.deliverOn).toLocaleDateString(); // stored in UTC, shown in the reader's time zone
  return (
    <article style={{ color: theme.text }}>
      <h2>{parcel.id}</h2>
      <p style={{ color: theme.status[parcel.status] }}>{WORDS[parcel.status]}</p>
      <p>Delivery day: {day}</p>
    </article>
  );
}
