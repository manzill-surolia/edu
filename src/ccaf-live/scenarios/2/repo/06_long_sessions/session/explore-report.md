Refund path: webhook.js `onReturnReceived` calls refunds.js `refund`, which checks ledger.js, calls provider.js,
then saves. The check and the save are two separate steps with a slow call between them.
The provider repeats its webhook after 30 seconds without an answer, so two runs can overlap.
