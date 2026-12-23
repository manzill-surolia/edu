interface UserCardProps {
  name: string;
  isActive: boolean;
}

export function UserCard({ name, isActive }: UserCardProps) {
  return (
    <div className="user-card">
      <h2>{name}</h2>
      <span>{isActive ? "Active" : "Inactive"}</span>
    </div>
  );
}
