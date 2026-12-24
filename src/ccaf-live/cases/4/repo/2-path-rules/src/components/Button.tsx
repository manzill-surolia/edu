import type { ReactNode } from "react";

interface ButtonProps {
  children: ReactNode;
  onClick: () => void;
  busy?: boolean;
}

/** While `busy`, the button says so and can't be pressed a second time. */
export function Button({ children, onClick, busy = false }: ButtonProps) {
  return (
    <button type="button" onClick={onClick} disabled={busy}>
      {busy ? "Please wait" : children}
    </button>
  );
}
