import { nights } from './nights';

const CENTS_PER_NIGHT = 2400;

export function priceInCents(arrive: string, leave: string): number {
  return nights(arrive, leave) * CENTS_PER_NIGHT;
}
