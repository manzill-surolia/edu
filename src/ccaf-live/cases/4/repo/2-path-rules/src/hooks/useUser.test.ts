import { renderHook, waitFor } from "@testing-library/react";
import { useUser } from "./useUser";

const fetchMock = jest.fn();

beforeEach(() => {
  fetchMock.mockReset();
  global.fetch = fetchMock;
});

describe("useUser", () => {
  test("gives the user once the answer is there", async () => {
    fetchMock.mockResolvedValue({ ok: true, json: async () => ({ id: 7, name: "Alice" }) });
    const { result } = renderHook(() => useUser(7));
    await waitFor(() => expect(result.current.user).toEqual({ id: 7, name: "Alice" }));
  });

  test("says so when the user can't be loaded", async () => {
    fetchMock.mockResolvedValue({ ok: false, status: 500 });
    const { result } = renderHook(() => useUser(7));
    await waitFor(() => expect(result.current.failed).toBe(true));
  });
});
