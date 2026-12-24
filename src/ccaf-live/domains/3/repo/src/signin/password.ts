const TOO_COMMON = ["password", "quillgate", "bookshop", "123456789012"];

/** What is wrong with a new password, one sentence per problem. An empty list means that it is fine. */
export function passwordProblems(password: string, email: string): string[] {
  const problems = [];
  if (password.length < 12) {
    problems.push("Use 12 characters or more.");
  }
  if (TOO_COMMON.some((word) => password.toLowerCase().includes(word))) {
    problems.push("This password is easy to guess.");
  }
  if (email && password.toLowerCase().includes(email.split("@")[0].toLowerCase())) {
    problems.push("Don't use your email address in it.");
  }
  return problems;
}

/** Did the customer type the same new password twice? */
export function sameTwice(first: string, second: string): boolean {
  return first !== "" && first === second;
}
