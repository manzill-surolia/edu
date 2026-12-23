const ledger = require("./ledger");
const provider = require("./provider");

async function refund(orderId, amountCents) {
  const done = await ledger.findRefund(orderId);
  if (done) return done;
  const result = await provider.sendRefund(orderId, amountCents); // slow: 5 to 40 seconds
  return ledger.saveRefund(orderId, amountCents, result.reference);
}

module.exports = { refund };
