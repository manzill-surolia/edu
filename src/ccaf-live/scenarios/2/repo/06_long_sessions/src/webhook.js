const { refund } = require("./refunds");

// The payment provider calls this when a return arrives at the warehouse. It calls again after 30 seconds
// when we don't answer in time.
async function onReturnReceived(req, res) {
  const { orderId, amountCents, eventId } = req.body;
  await refund(orderId, amountCents);
  res.status(200).json({ ok: true, eventId });
}

module.exports = { onReturnReceived };
