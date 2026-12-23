import { checkUserId, getUser } from "./users.js";

const request = { params: { userId: "U-101" }, path: "/api/users/U-101", method: "GET" };
const log = { error: jest.fn() };
let res;

beforeEach(() => {
  jest.clearAllMocks();
  res = { status: jest.fn(() => res), json: jest.fn() };
});

describe("GET /api/users/:userId", () => {
  test("answers with the user", async () => {
    const users = { findById: async () => ({ id: "U-101", name: "Alice" }) };
    await getUser({ users, log })(request, res);
    expect(res.json).toHaveBeenCalledWith({ success: true, data: { id: "U-101", name: "Alice" }, error: null });
  });

  test("answers 404 when nobody has that id", async () => {
    await getUser({ users: { findById: async () => null }, log })(request, res);
    expect(res.status).toHaveBeenCalledWith(404);
  });

  test("answers 500 and logs the endpoint when the database fails", async () => {
    const users = { findById: async () => { throw new Error("no connection"); } };
    await getUser({ users, log })(request, res);
    expect(res.status).toHaveBeenCalledWith(500);
    expect(log.error).toHaveBeenCalledWith("getUser failed", expect.objectContaining({ endpoint: request.path }));
  });

  test("stops an id of the wrong shape with a 400", () => {
    const next = jest.fn();
    checkUserId({ params: { userId: "Alice" } }, res, next);
    expect(res.status).toHaveBeenCalledWith(400);
    expect(next).not.toHaveBeenCalled();
  });
});
