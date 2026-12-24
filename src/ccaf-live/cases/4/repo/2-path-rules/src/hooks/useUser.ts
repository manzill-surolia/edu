import { useEffect, useState } from "react";

export interface User {
  id: number;
  name: string;
}

/** Loads one user. `user` is null until the answer is there; `failed` is true when there is none. */
export function useUser(id: number) {
  const [user, setUser] = useState<User | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = true; // false once the page asks for somebody else
    setUser(null);
    setFailed(false);
    fetch(`/users/${id}`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`status ${res.status}`))))
      .then((found: User) => current && setUser(found))
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [id]);

  return { user, failed };
}
