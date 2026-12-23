# Log format

- One JSON object per line with `level`, `event` and `parcelId`. `src/shared/log.ts` writes it.
- `event` is a fixed name such as `order.created`, never a sentence.
