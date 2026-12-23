import { expect, test } from 'vitest';
import { createBooking } from './bookings';

test('refuses a booking without dates', () => {
  expect(createBooking({ pitch: 'P-07' })).toMatchObject({ code: 'invalid_booking' });
});
