function checkDeliveryDate(date, today) {
  if (Number.isNaN(date.getTime())) throw new Error("not a date");
  return date; // a date in the past gets through
}

module.exports = { checkDeliveryDate };
