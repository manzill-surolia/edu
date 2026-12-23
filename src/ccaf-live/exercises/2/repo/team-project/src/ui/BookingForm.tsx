import moment from 'moment';
import { priceInCents } from '../lib/price';

export function BookingSummary({ arrive, leave }: { arrive: string; leave: string }) {
  const total = (priceInCents(arrive, leave) / 100).toFixed(2);
  return (
    <p>
      {moment(arrive).format('ddd D MMM')} to {moment(leave).format('ddd D MMM')}: ${total}
    </p>
  );
}
