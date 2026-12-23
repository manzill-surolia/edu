import moment from 'moment';
import { useState } from 'react';
import { priceInCents } from '../lib/price';

export function BookingSummary({ arrive, leave }: { arrive: string; leave: string }) {
  const total = (priceInCents(arrive, leave) / 100).toFixed(2);
  return (
    <p>
      {moment(arrive).format('ddd D MMM')} to {moment(leave).format('ddd D MMM')}: ${total}
    </p>
  );
}

export function BookingForm({ onBook }: { onBook: (arrive: string, leave: string) => void }) {
  const [arrive, setArrive] = useState('');
  const [leave, setLeave] = useState('');
  return (
    <form onSubmit={(event) => { event.preventDefault(); onBook(arrive, leave); }}>
      <input type="date" aria-label="Arrive" value={arrive} onChange={(event) => setArrive(event.target.value)} required />
      <input type="date" aria-label="Leave" value={leave} onChange={(event) => setLeave(event.target.value)} required />
      {arrive && leave && <BookingSummary arrive={arrive} leave={leave} />}
      <button>Book</button>
    </form>
  );
}
