# How the MCQs are written

These rules apply to every multiple-choice question on the site and in the practice assessments. They follow the style of AZ-305 items. A scenario states requirements and constraints, and you pick the design that meets all of them at the stated priority. That priority is the lowest cost, the least administrative effort, the highest availability or the least downtime. `build_site.py` checks the measurable parts (see "What the build checks").

## The question

- **Ground it in a scenario.** Give numbers, regions, SLAs, RPO/RTO, data sizes, user counts and what already exists ("120 VMs in two regions", "RPO of 15 minutes", "the app uses Windows authentication").
- **Name the criterion that picks the answer.** Use wording such as "minimize cost", "minimize administrative effort", "meet the requirement with the least downtime" or "the most secure option". Several options often work. The criterion is what makes exactly one of them right.
- **Don't hint the mechanism.** Don't ask "Which service queues messages?" Ask "What should you recommend to decouple the order service?"
- End the stem with `?`. A multiple-response stem ends with `? (Pick two.)`.

## The options

- **Use one form and voice for all options.** If the correct option is "Service + how it's configured", every option takes that form.
- **Match the lengths.** The correct option is at most 1.35× the average wrong option; aim for 1.0–1.15. The correct option must not be the longest by default. Across the site it is the longest in 40% of questions at most.
- **The correct option states the action, not why it works.** The reason under it carries the justification.
- **No giveaway words in wrong options:** discard, hide, ignore, skip, hope, just, simply, randomly, manually, always, never, entirely. No absurd fixes: every wrong option should sound like something a junior architect might propose.
- **Spread the answer letters evenly over A–D.** Never put three questions in a row on a page with the same letter.

## Wrong-option patterns (use at least two per question)

1. **Adjacent service, wrong job.** It is a real service that solves a neighbouring problem. Examples: Event Grid where ordered, transactional messaging needs Service Bus; Traffic Manager where HTTP path routing needs Front Door; Azure Backup where an RTO in minutes needs Site Recovery.
2. **Right service, wrong tier or SKU.** Examples: Basic where zone redundancy needs Standard or Premium; LRS where a regional outage needs GRS; General Purpose where in-memory OLTP needs Business Critical.
3. **Wrong scope.** Examples: a policy at a resource group where the requirement spans every subscription (management group); a role at the subscription where least privilege needs a resource group; one VNet where many need a hub.
4. **Heavier than needed.** The design meets the goal but costs more or needs more admin than the requirement allows: a dedicated cluster, a second region, custom code, a VM where a PaaS service fits.
5. **Cheaper but misses a requirement.** The design cuts cost but breaks RPO, RTO, the SLA, compliance or performance.
6. **Legacy or retired.** Examples: the Log Analytics agent (MMA), classic resources, unmanaged disks, Azure AD Graph. These are never right for a new design.
7. **Manual where automation is asked for.** A runbook, a script or per-resource setup where policy, a built-in feature or IaC meets "minimize administrative effort".
8. **Misread limit or capability.** A limit or capability is misread, for example "Azure SQL Database supports cross-database queries the same way SQL MI does", or "Azure Files supports NFS over SMB shares". Use this only when the page or the docs confirm the real behaviour.
9. **Identity mix-ups.** Examples: a service principal secret where a managed identity fits; Entra B2B where customers need External ID; PIM where access reviews are asked for.

A good wrong option is often the right answer to another question on the site. The candidate has to know which problem it solves.

## The reasons

- **Put a reason under every option**, one or two sentences. Under the correct option, start with `Correct.` and say why it meets the deciding criterion. Under each wrong option, say the one requirement it misses, and, where it helps, when it would be the right choice.
- Inline `code` and **bold** render in reasons, options and setups.
- The Why panel (`why`) is optional. Use it for one `Key point: …` line when a rule of thumb helps.

## Correctness

- **Exactly one answer is defensible** (exactly N for multiple response). If a wrong option could be argued correct, change it or sharpen the criterion.
- **Stay current.** Use the names Microsoft uses now:
  - Microsoft Entra ID (not Azure AD) and Microsoft Entra External ID
  - Microsoft Defender for Cloud
  - Azure Monitor Agent
  - Azure Database Migration Service
  - Azure Migrate
  - Azure SQL Managed Instance
  - Azure Cosmos DB for NoSQL / MongoDB / Apache Cassandra / Apache Gremlin / Table / PostgreSQL
  - Azure Container Apps
  - Azure Front Door Standard/Premium
  - Azure Virtual WAN
  - Microsoft Fabric where analytics fits, but Azure Synapse Analytics and Azure Data Factory remain valid exam answers
- **State every fact the answer depends on** in the scenario: the existing environment, the region pairs, the licence, the size.
- **Never invent features, SKUs or limits.** When unsure, check learn.microsoft.com.

## Multiple-response items

- The stem says how many to pick: "Which two actions should you take? (Pick two.)". Each item has 5 options and 2 answers.
- Each correct option stands on its own and meets part of the requirement.
- The correct options must not be the two longest. Aim for an average correct ÷ average wrong ratio of 1.0–1.15.
- Spread the correct letters over A–E across the site.

## What the build checks

`python build_site.py` prints `mcq balance:` with the answer letters, how many correct options are the longest, the median length ratio and any giveaway words. For multiple-response items it prints the same on a separate line. It also prints a `warning:` line for:

- an option over 1.35×
- a giveaway word
- three answers in a row with the same letter
- a missing reason
- the wrong number of options
- a stem that doesn't end with `?`
- a multiple-response stem that doesn't say how many to pick

Targets:

- each letter at 20–30%
- the correct option longest in 40% of questions or fewer
- a median ratio of 1.15 or less
- 0 giveaway words
- 0 warnings
