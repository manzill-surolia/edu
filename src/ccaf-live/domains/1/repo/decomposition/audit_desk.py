"""
The audit desk: a chain when the steps are known, a plan when not.

Each job gets the shape that fits it, before any call to Claude.
  - A chain: one call per document, then one across them.
  - A plan: map, plan, look, and plan again after a finding.
handle() picks task decomposition patterns appropriate to the workflow:
prompt chaining for predictable multi-aspect reviews (a claim file),
dynamic decomposition for open-ended investigation tasks (Q-1).

Run:
  python -m decomposition.audit_desk          scripted replies, no key
  python -m decomposition.audit_desk --live   real Claude (key in .env)
"""

from __future__ import annotations

from dataclasses import dataclass

from backend import audit_files, store
from decomposition.file_review import FileReview
from decomposition.open_question import QUESTION_ID, Investigation, question
from loop.agent_loop import quiet

INSIDE, BETWEEN = "inside a document", "between documents"


@dataclass(frozen=True)
class Job:
    """A job as the person who sets it up describes it, before the first call to Claude."""
    subject: str  # a claim, or the number of an open question
    task: str
    steps_known: bool  # could you write down all steps now, whatever they find?
    checks: tuple[str, ...] = ()  # the different kinds of check it needs


#   Good practice: before you write a prompt, ask whether you could list every step now: if yes, build a fixed pipeline; if each result changes the next step, let the model plan.

#   Bad practice: forcing an open question into a fixed pipeline, or letting the model plan a routine check: the first misses what turns up, the second varies from run to run.

# shape_of(): picks the shape of a job's work, before any call.
#   def shape_of(...)   makes a function with this name
#   job: Job            input: one job, an object of the class Job
#   -> tuple[str, str]  returns two texts: the shape, and why
def shape_of(job: Job) -> tuple[str, str]:
    # Step 1:

    # "not" turns True and False around: this runs when nobody can list the steps yet. return A, B gives back both texts.
    if not job.steps_known:
        return "adaptive plan", "each finding can change the next step"

    # len(job.checks) counts the kinds of check. With more than one, the work is a chain: a pass for each kind.
    if len(job.checks) > 1:
        return "chain", f"known steps, {len(job.checks)} kinds of check"

    # We only get here when no if above returned: known steps with one kind of check, so one pass is enough.
    return "single pass", "known steps, one kind of check"


# handle(): takes one job from start to end, in the shape that fits it.
#   def handle(...)  makes a function with this name
#   client           the connection to the model
#   job: Job         input: one job, an object of the class Job
#   log=quiet        where the log goes; quiet writes it nowhere
#   -> dict          returns what was filed in store.AUDITS
def handle(client, job: Job, log=quiet) -> dict:
    # shape_of() gives back two texts. "_" takes the one we don't use here.
    shape, _ = shape_of(job)

    # An open question: the model plans, and plans again after a finding.
    #   Investigation(client, log)  makes the object for the question
    #   .run()                      starts it; gives back what was filed
    if shape == "adaptive plan":
        return Investigation(client, log).run()

    # A claim file: code holds the steps, the same ones every time.
    #   FileReview(...)          makes the object for this claim file
    #   across=shape == "chain"  True for a chain: compare the documents
    return FileReview(client, job.subject, log).run(across=shape == "chain")


def claim_job(claim_id: str) -> Job:
    """The check of a claim file. With one document there is nothing between documents to check."""
    claim, count = store.claim(claim_id), len(audit_files.claim_file(claim_id)["documents"])
    task = f"check the file of the {claim['what']}, ${claim['amount']:,.2f}, {count} document{'s' * (count > 1)}"
    return Job(claim_id, task, True, (INSIDE, BETWEEN) if count > 1 else (INSIDE,))


# The desk's three jobs. main() runs each one with handle(client, job).
#   (..., ..., ...)        a tuple: a list that never changes
#   claim_job("CL-306")    describes a file of 7 documents: a chain
#   Job(QUESTION_ID, ...)  describes the open question Q-1
#   steps_known=False      nobody can list its steps: adaptive plan
#   claim_job("CL-304")    describes one document: a single pass
JOBS = (claim_job("CL-306"), Job(QUESTION_ID, f"answer a question. {question()}", steps_known=False), claim_job("CL-304"))


def result_of(subject: str) -> str:
    """What the audit desk has filed, read from the backend."""
    audit = store.AUDITS[subject]
    if subject == QUESTION_ID:
        return f"{audit['explained']:.0%} of the rise explained, {'a cause filed' if audit['cause'] else 'no cause'}"
    count, between = len(audit["points"]), sum(p["against"] is not None for p in audit["points"])
    return (f"{count} point{'s' * (count != 1)}, {between or 'none'} between documents; "
            f"${audit['waits']:,.2f} of ${store.claim(subject)['amount']:,.2f} waits for an answer")


def main() -> None:
    from claude_env import LIVE, get_client
    from decomposition import old_desk
    from demo.audit_jobs import SCRIPT
    from explain import explained

    say = explained({
        1: "Pick the shape before the first call: are all steps known, and is there more than one kind of check?",
        2: "One document per call, always with the same instructions, so each gets the same attention.",
        3: "Code lists the subjects that several documents speak about. That is the map for the next call.",
        4: "One more call looks only between the documents. It isn't told what was found, so it looks for itself.",
        5: "For an open question code draws a map first. The first plan starts from it and is still a guess.",
        6: "One look-up at a time. When a result changes what is worth doing, a new plan replaces the old one.",
        7: "The work ends when enough is explained, not when the plan is empty. Code adds up the share.",
    })
    client = get_client(SCRIPT)
    review, why, small = JOBS

    print("Three jobs for the audit desk:")
    for job in JOBS:
        print(f"  {job.subject}: {job.task}")

    if not LIVE:  # the problem first: the first two jobs at the desk as it was, on scripted replies
        store.reset()
        print("\nBEFORE")
        print(f"  {review.subject}, all documents in one request:\n    {old_desk.all_at_once(client, review.subject)}\n"
              f"    result: {result_of(review.subject)}")
        print(f"  {why.subject}, three steps written down beforehand:\n    {old_desk.fixed_plan(client)}\n    result: {result_of(why.subject)}")

    store.reset()
    print("\nAFTER: the job decides the shape")
    for job in JOBS:
        shape, reason = shape_of(job)
        say(f"[1] {job.subject}: {shape} ({reason})")

    def end(job: Job, calls: int) -> None:
        print(f"    result: {result_of(job.subject)}\n    {calls} call{'s' * (calls != 1)} to Claude")

    print(f"\n{review.subject}, a chain")
    audit = handle(client, review, say)
    print(f"    {old_desk.same_line(review.subject)}")
    end(review, audit["calls"])

    print(f"\n{why.subject}, an adaptive plan")
    audit = handle(client, why, say)
    print(f"    cause: {audit['cause'] or 'none, a person goes on from here'}")
    end(why, audit["calls"])

    print(f"\n{small.subject}, a single pass")
    end(small, handle(client, small)["calls"])


if __name__ == "__main__":
    main()
