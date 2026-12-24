import { useUser } from "../hooks/useUser";

export function Profile({ userId }: { userId: number }) {
  const { user, failed } = useUser(userId);
  if (failed) return <p role="alert">We can't show your profile right now.</p>;
  if (!user) return <p>Loading</p>;
  return <h1>Hello {user.name}</h1>;
}
