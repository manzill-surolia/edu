import { expect, test } from 'vitest';
import { nights } from './nights';

test('counts a one-night stay as 1', () => {
  expect(nights('2026-07-14', '2026-07-15')).toBe(1);
});
