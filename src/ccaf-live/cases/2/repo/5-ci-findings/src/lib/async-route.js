// Wraps an async route: when it throws, Express answers with status 500 instead of leaving the customer waiting.
function asyncRoute(route) {
  return (req, res, next) => Promise.resolve(route(req, res, next)).catch(next);
}

module.exports = { asyncRoute };
