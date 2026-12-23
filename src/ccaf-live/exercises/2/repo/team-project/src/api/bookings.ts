import moment from 'moment';
import { z } from 'zod';
import { priceInCents } from '../lib/price';

const Booking = z.object({ pitch: z.string(), arrive: z.string(), leave: z.string() });

export function createBooking(body: unknown) {
  const parsed = Booking.safeParse(body);
  if (!parsed.success) return { code: 'invalid_booking', message: 'Check the pitch and dates.' };
  const { pitch, arrive, leave } = parsed.data;
  if (moment(arrive).isBefore(moment(), 'day')) return { code: 'past_date', message: 'Arrival is in the past.' };
  return { pitch, arrive, leave, cents: priceInCents(arrive, leave) };
}
