# How the MCQs are written

These rules apply to every multiple-choice question on the site: the five on each study page and the ones written only for the practice exams. No script reads this file. `build_site.py` checks the parts that can be measured (see "What the build checks").

## The question

- **Ground it in a situation.** Name the services, SKUs, address ranges and the symptom: "users in the branch reach 10.20.1.4 but not 10.20.2.4", "the gateway is VpnGw1 with 30 P2S users". Every fact the answer depends on is stated in the setup or the question.
- **Name the criterion that picks the answer.** Use "with the least administrative effort", "at the lowest cost", "without exposing the service to the internet", "most likely cause", or a constraint from the setup. When several options would work, the criterion is what makes exactly one of them right.
- **Don't hint the mechanism.** "Which feature *inspects* traffic between spokes?" points straight at the firewall. Ask "What should you deploy so that traffic between spokes meets the policy?" instead.
- **End the stem with `?`.** A multiple-response stem ends with `? (Select 2.)`.

## The options

- **One form and voice for all four.** If the correct option is "Service; where it goes", every option is "Service; where it goes".
- **Length.** The correct option is at most 1.35× the average wrong option; aim for 1.0–1.15. It is not the longest by default.
- **The correct option states the action, not why it works.** The justification goes in its reason.
- **No giveaway words in wrong options:** discard, hide, ignore, skip, hope, just, simply, randomly, manually, always, never, entirely. No absurd fixes. Every wrong option has to sound like it could work to someone who half-knows Azure networking.
- **Answer letters are spread evenly over A–D.** On a page, the four single-answer cards use four different letters. Never three questions in a row with the same letter.

## Wrong-option patterns

Each question uses at least two different patterns.

1. **Neighbouring service.** The service next to the right one: Traffic Manager where Front Door is needed, a service endpoint where a private endpoint is needed, NSG where Azure Firewall is needed, Load Balancer for HTTP path routing.
2. **Right service, wrong SKU or tier.** Basic where Standard is needed, a VPN SKU that can't do BGP or zone redundancy, Front Door Standard where Premium's Private Link origin is needed, ExpressRoute Standard where Premium's global reach across geopolitical regions is needed.
3. **Right idea, wrong place.** The NSG on the GatewaySubnet, the route table on the wrong subnet, the private DNS zone linked to the wrong VNet, the WAF policy on the wrong listener.
4. **Heavier than needed.** An NVA, a new hub or an ExpressRoute circuit where a setting would do. Say in the reason when it *would* be right.
5. **Feature limit misremembered.** Peering is not transitive; a UDR can't override a more specific route with a less specific one; service endpoints don't work from on-premises; Basic public IPs are retired.
6. **Root cause blamed on a working component.** For "most likely cause" questions: blame the part of the path that the setup shows working.
7. **A setting that sounds real but doesn't exist.** Use it only in recall questions, and only when the page or the docs confirm the real mechanism.

A good wrong option is often a correct technique from another skill. The candidate has to know which problem it solves.

## The reasons

- **One under every option**, one or two sentences, naming its own option only. The correct option's reason says why it works; each wrong option's reason says the one thing that makes it fail, and when it *would* be the right call if that applies.
- **The `why` list** (the Why panel) holds one or two lines: the rule to remember. A line may be a code block (`{"code": [...], "lang": "bash"}`) or a table.
- **Plain text.** No markdown: `**` and backticks show literally.

## Correctness

- **Exactly one answer is defensible** (exactly N for multiple response). If a wrong option could be argued correct, change it or name the deciding criterion in the question.
- **Current Azure.** Write to the platform as of late 2026: Basic public IPs and Basic Load Balancer are retired, VPN gateways use the AZ SKUs (VpnGw1AZ–VpnGw5AZ) for new deployments, Front Door means Standard/Premium (classic is retiring), Network Watcher's NSG flow logs are being replaced by virtual network flow logs. Where the exam still tests an older behaviour, the correct option must stay correct today.
- **Test each batch for answerability.** A reader who sees only the setup, question and options must land on the key.

## Multiple-response items

- **Say how many.** `"select": 2`, the stem ends `(Select 2.)`, and `answers` names both letters.
- **Select 2 of 5.** Five options, A–E. Each correct option stands on its own; don't split one answer into two halves.
- **Length.** The average correct option is 1.0–1.15× the average wrong one, no correct option is over 1.35×, and the two correct options must not be the two longest.
- **Spread the correct letters** over A–E across cards.

## Practice assessments

Each of the five exams has 50 questions: ten under each of five of the six case studies, at the study guide's domain weights (D1 14, D2 12, D3 9, D4 6, D5 9). Every study-page card appears in exactly one exam; the rest are written for the exams. New questions follow every rule above, plus:

- **Frame it in the case study.** The setup puts the question inside the scenario (Contoso's hub, Fabrikam's branches, Tailwind's shop…) with its own numbers.
- **No near-duplicates** of a study-page card or another new question: test a different objective of the skill, or a different situation.
- **Four options for a single answer, five for multiple response**, a reason under every option, a title, and `domain`/`task` that match (`"domain": 2, "task": "2.3"`).

## What the build checks

`build_site.py` prints `mcq balance:` with the answer-letter counts, how many correct options are strictly the longest, the median correct ÷ average-wrong length ratio and the giveaway words found in wrong options. It prints an `mcq warning:` line for any question over 1.35×, a giveaway word in a wrong option, or three questions in a row with the same letter. Targets: each letter 20–30%, correct option longest in 40% of questions or fewer, median ratio 1.15 or less, no giveaway words.

Multiple-response cards are counted apart on `mcq balance, multiple response:`. Targets: correct options all longest in 0 cards, median ratio 1.15 or less.
