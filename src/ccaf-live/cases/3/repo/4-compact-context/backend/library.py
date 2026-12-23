"""
The pretend web and the pretend documents: 17 invented sources on quantum computing in finance, held in memory.

A search returns whole pages, as a real one does: the menu, the article, the cookie notice. That is the point of this
case study. A subagent has to read all of it, and the coordinator doesn't. Nobody and nothing in these pages is real.
"""

from __future__ import annotations

TOPIC = "quantum computing in finance"
DOMAINS = ("portfolio optimization", "risk analysis", "error correction", "fraud detection", "derivative pricing",
           "quantum-safe cryptography", "regulatory compliance", "hybrid protocols")

MENU = "Home | News | Research | Events | Jobs | Subscribe | Sign in. You are here: Home > Finance > Technology > Quantum."
FOOTER = ("We use cookies to improve this page. Accept all, or manage your choices. Related: Ten terms you should know. Our "
          "newsletter comes out every Friday. All rights reserved. Terms of use, privacy, contact, imprint.")

# who finds it, domain, kind of source, date, title, article
_PAGES = [
    ("web-search", "portfolio optimization", "news", "2023-03-14", "Halden Bank tries a quantum portfolio", (
        "Halden Bank let a quantum computer choose a mix of 60 assets in a test. The result was within 2 percent of the "
        "bank's own software. The bank's software needed a tenth of the time.")),
    ("web-search", "portfolio optimization", "industry_report", "2024-02-06", "Asset managers and quantum pilots", (
        "Nine of the 40 asset managers in this survey have a quantum pilot for portfolios. None of the nine uses it for real "
        "trades. Most of them expect the first real use around 2030.")),
    ("web-search", "portfolio optimization", "peer_reviewed", "2023-09-20", "Portfolio selection on noisy machines", (
        "With more than 100 assets the quantum method fell behind a normal solver. Noise was the main cause, not the method "
        "itself. A normal solver that starts from the quantum result finished 15 percent sooner.")),
    ("web-search", "risk analysis", "peer_reviewed", "2021-06-02", "Fewer samples for risk estimates", (
        "In theory a quantum computer needs far fewer samples than a Monte Carlo simulation for the same risk estimate. The "
        "gain is quadratic, not exponential. Loading the market data takes away most of the gain on machines of today.")),
    ("web-search", "risk analysis", "news", "2024-04-18", "Insurer Norvik stops its risk pilot", (
        "The insurer Norvik ended its quantum risk pilot after 18 months. Its team says that loading the data took longer "
        "than the calculation. Norvik wants to look again when machines correct their own errors.")),
    ("web-search", "risk analysis", "industry_report", "2023-11-09", "Risk teams: what they wait for", (
        "Two thirds of the risk teams asked wait for machines with error correction. A third of them train staff already. "
        "Only one team has a budget for a quantum computer of its own.")),
    ("web-search", "error correction", "peer_reviewed", "2024-01-25", "Error correction and the size of a pricing job", (
        "A useful pricing job needs thousands of logical qubits. One logical qubit takes hundreds of physical ones. The "
        "authors expect that such a machine is more than five years away.")),
    ("web-search", "error correction", "news", "2023-12-07", "A chip that gets better as it grows", (
        "A research chip made fewer errors after its code was made larger. That was the first time for this kind of chip. The "
        "test ran for one hour and calculated nothing of use.")),
    ("web-search", "fraud detection", "industry_report", "2023-07-19", "Quantum models for card fraud", (
        "A quantum model found as many fraud cases as a normal one on a small data set. It needed 200 times longer. The report "
        "calls fraud detection the weakest case for quantum computers in a bank.")),
    ("web-search", "fraud detection", "news", "2022-10-03", "Payment firm Lumo drops quantum fraud test", (
        "The payment firm Lumo tested a quantum fraud model on 5,000 payments. The model was not better than the one in use. "
        "Lumo spends the money on better data now.")),
    ("web-search", "quantum-safe cryptography", "industry_report", "2024-03-12", "Banks and the change to new keys", (
        "Only four of 30 banks know where all their old encryption keys are. The change to quantum-safe keys takes about seven "
        "years in a large bank. Stored data is at risk now, because it can be copied today and opened later.")),
    ("web-search", "quantum-safe cryptography", "news", "2023-08-24", "Payment network tests quantum-safe keys", (
        "A payment network ran quantum-safe keys for a month. Messages got 30 percent larger. No payment was late.")),
    ("document-analysis", "derivative pricing", "peer_reviewed", "2022-05-11", "Option pricing with amplitude estimation", (
        "The paper prices a simple option on a simulator, not on a real machine. The error halves with half as many steps as "
        "in the usual method. Options that depend on several assets need a circuit that is far too deep today.")),
    ("document-analysis", "derivative pricing", "peer_reviewed", "2024-02-28", "What a pricing advantage would cost", (
        "The authors list all the parts of a pricing job on a future machine. The job takes minutes there, and seconds on a "
        "graphics card today. The advantage starts only with portfolios of thousands of contracts.")),
    ("document-analysis", "regulatory compliance", "industry_report", "2024-01-30", "Supervisor's note on quantum models", (
        "A bank must be able to explain a quantum model like any other model. It has to keep the normal model running next to it "
        "for a year. The note says nothing about machines that are rented from a cloud provider.")),
    ("document-analysis", "regulatory compliance", "industry_report", "2023-06-15", "Audit guide: models that give odds", (
        "A quantum computer gives a slightly different answer each time, so an auditor needs the number of runs. The guide asks "
        "for a fixed tolerance that is written down before the first run. Small banks may use the vendor's test reports.")),
    ("document-analysis", "regulatory compliance", "peer_reviewed", "2023-10-05", "Who is liable for a quantum error", (
        "The bank is liable for a wrong price, not the maker of the machine. Contracts of 12 vendors exclude errors caused by "
        "noise. The authors ask for a rule before the first bank trades with such a model.")),
]


READ: list[str] = []  # the url of every page that was sent, in order. A run checks here what was really read


def reset() -> None:
    """Every run and every test begins with nothing read."""
    READ.clear()


def read_again() -> int:
    """How many pages were sent a second time."""
    return len(READ) - len(set(READ))


def search(who: str, domain: str) -> list[dict]:
    """The whole pages that this kind of subagent finds on one domain. [] is a true answer: there is nothing."""
    host = "web.example" if who == "web-search" else "papers.example"
    pages = [{"url": f"https://{host}/{title.lower().replace(' ', '-').replace(':', '')}", "title": title, "source_type": kind,
              "publication_date": date, "text": f"{MENU}\n\n{article}\n\n{FOOTER}"}
             for finder, about, kind, date, title, article in _PAGES if (finder, about) == (who, domain)]
    READ.extend(page["url"] for page in pages)
    return pages
