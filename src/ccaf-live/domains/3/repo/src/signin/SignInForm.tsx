import { FormEvent, useState } from "react";
import { Attempts, secondsToWait, wrongTry } from "./attempts";

interface SignInFormProps {
  signIn: (email: string, password: string) => Promise<boolean>;
  onDone: () => void;
}

/** Email and password. After five wrong tries the customer has to wait before the next one. */
export function SignInForm({ signIn, onDone }: SignInFormProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [attempts, setAttempts] = useState<Attempts>({ wrong: 0, last: 0 });
  const [problem, setProblem] = useState("");

  async function send(event: FormEvent) {
    event.preventDefault();
    const wait = secondsToWait(attempts, new Date());
    if (wait > 0) {
      setProblem(`Too many tries. Please wait ${wait} seconds.`);
      return;
    }
    try {
      if (await signIn(email.trim(), password)) {
        onDone();
      } else {
        setAttempts(wrongTry(attempts, new Date()));
        setProblem("The email or the password is wrong. Please try again.");
      }
    } catch {
      setProblem("We could not sign you in. Please try again in a minute.");
    }
  }

  return (
    <form onSubmit={send}>
      <label>
        Email
        <input type="email" value={email} onChange={(event) => setEmail(event.target.value)} />
      </label>
      <label>
        Password
        <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} />
      </label>
      <button>Sign in</button>
      {problem && <p role="alert">{problem}</p>}
    </form>
  );
}
