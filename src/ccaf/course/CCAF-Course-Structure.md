# Claude Certified Architect (CCAR-F) - 2026 Exam Prep

> Complete CCAR-F (Previously CCA-F) certification prep: all 5 domains - agentic architecture & orchestration, and more

- **Source:** https://www.udemy.com/course/certified-claude-architect-masterclass-2026/ (Udemy course id 7150101)
- **Instructor:** Jacob Bushong (CISSP, CISM, CISA, etc)
- **Rating:** 4.17 · **Students:** 31,119 · **Last updated:** 2026-09-28
- **Totals:** 21 sections · 136 lectures · 18 section quizzes · 2 practice exams · 15:03:04 of video
- **Extracted:** 2026-10-02 from Udemy's public course API. This is only the public outline. Lecture videos and quiz questions are paid content and are not included.

## Exam domains and weights

| Exam domain | Weight | Course sections |
|---|---|---|
| D1 — Agentic Architecture & Orchestration | 27% | 2–5 (labelled D1) |
| D2 — Claude Code Configuration & Workflows | 20% | 9–12 (labelled D3: Claude Code) |
| D3 — Prompt Engineering & Structured Output | 20% | 13–15 (labelled D4: Prompt Engineering) |
| D4 — Tool Design & MCP Integration | 18% | 6–8 (labelled D2: Tool Design & MCP) |
| D5 — Context Management & Reliability | 15% | 16–19 (labelled D5) |

> The course's section labels number the domains differently from the exam blueprint. Course D2 is Tool Design & MCP, course D3 is Claude Code, and course D4 is Prompt Engineering.

## Domain topic coverage (from the course description)

### D1 — Agentic Architecture & Orchestration (27% of the exam)

Defining agentic systems — autonomy, tool use, and the action loop, agents vs. workflows vs. conversational systems, when to use agentic architecture vs. simpler patterns, task analysis and decomposition strategies, sequential vs. parallel execution patterns, dynamic planning, replanning, and ambiguity handling, orchestrator-subagent model — roles, scope, and context isolation, multi-agent topology patterns — hub-and-spoke, pipeline, peer-to-peer, agent communication, handoff schemas, and error propagation, state and session management — in-context vs. external memory, error classification — tool, reasoning, and environment errors, fallback and retry strategies, programmatic enforcement vs. prompt-based guardrails, human-in-the-loop escalation design.

### D2 — Claude Code Configuration & Workflows (20% of the exam)

Claude code architecture — tool system and execution model, project setup, context management, and session continuity, user, project, and team-level claudemd — hierarchy and precedence, path-specific rules, subdirectory config, and .claudeignore, writing effective claudemd instructions for teams, custom slash commands — creation, structure, and distribution, skills — skillmd, frontmatter, triggers, and enterprise deployment, subagents in claude code — configuration, scope, and delegation, hooks — lifecycle events, implementation, and exit code conventions, useful hook patterns — logging, safety nets, and automation, claude code sdk — programmatic session control, ci/cd integration — non-interactive mode and the -p flag.

### D3 — Prompt Engineering & Structured Output (20% of the exam)

Clarity, specificity, and instruction design, system prompts — structure, role definition, and context injection, xml tags and document structure for complex prompts, few-shot prompting and high-quality example design, chain-of-thought and extended thinking, prefilling, output steering, and format anchoring, temperature, top_p, top_k — generation parameter control, multi-turn conversation design and context accumulation, json mode and schema-constrained output, tool use for structured data extraction and validation loops, prompt evaluation — test datasets, grading, and regression testing.

### D4 — Tool Design & MCP Integration (18% of the exam)

Tool descriptions as routing mechanisms, tool input schema design — parameters, enums, and constraints, tool error handling, idempotency, and partial success, mcp architecture — servers, clients, and the three primitives, building mcp servers — defining and exposing tools, resources and prompt templates in mcp, mcp clients — discovery, invocation, and multi-server routing, mcp transport mechanisms — stdio vs. streamablehttp, advanced mcp features — sampling, notifications, and roots, mcp security — access scoping, authentication, and production hardening.

### D5 — Context Management & Reliability (15% of the exam)

Context window architecture — tokens, limits, and cost tradeoffs, the lost in the middle effect — evidence and mitigation, rag architecture — chunking, embedding, and the retrieval pipeline, semantic search, bm25, and hybrid retrieval, multi-index rag, production hardening, and citation, prompt caching — eligibility rules, cache placement, and cost impact, batch api — 50% cost savings, 24-hour window, and workload design, long-conversation coherence, compaction, and session memory.

## Full curriculum

| # | Section | Lectures | Length | Assessment |
|---|---|---|---|---|
| 1 | Welcome | 2 | 08:20 | – |
| 2 | D1: Agentic Architecture - Foundations | 7 | 42:42 | 1A Quiz (11 questions) |
| 3 | D1: Agentic Architecture - Task Decomposition & Planning | 6 | 40:47 | 1B Quiz (12 questions) |
| 4 | D1: Agentic Architecture - Multi-Agent Orchestration | 7 | 52:39 | 1C Quiz (15 questions) |
| 5 | D1: Agentic Architecture - Reliability & Human Oversight | 9 | 01:05:31 | 1D Quiz (16 questions) |
| 6 | D2: Tool Design & MCP - Tool Design Fundamentals | 11 | 01:06:21 | 2A Quiz (16 questions) |
| 7 | D2: Tool Design & MCP - Building MCP Servers | 7 | 51:16 | 2B Quiz (13 questions) |
| 8 | D2: Tool Design & MCP - MCP Production & Built-in Tools | 8 | 57:59 | 2C Quiz (15 questions) |
| 9 | D3: Claude Code - Architecture & Setup | 5 | 37:20 | 3A Quiz (5 questions) |
| 10 | D3: Claude Code - CLAUDE.md Configuration | 8 | 50:41 | 3B Quiz (9 questions) |
| 11 | D3: Claude Code - Slash Commands, Skills & Subagents | 9 | 01:00:21 | 3C Quiz (13 questions) |
| 12 | D3: Claude Code - Hooks, SDK & CI/CD | 3 | 21:02 | 3D Quiz (9 questions) |
| 13 | D4: Prompt Engineering - Writing Effective Prompts | 6 | 40:10 | 4A Quiz (12 questions) |
| 14 | D4: Prompt Engineering - Advanced Prompting Techniques | 8 | 56:40 | 4B Quiz (18 questions) |
| 15 | D4: Prompt Engineering - Structured Output & Evaluation | 10 | 01:15:29 | 4C Quiz (13 questions) |
| 16 | D5: Context Management - The Context Window | 7 | 43:22 | 5A Quiz (12 questions) |
| 17 | D5: Context Management - Multi-Agent Failure Modes | 6 | 40:30 | 5B Quiz (12 questions) |
| 18 | D5: Context Management - Cross-Session Knowledge & Coherence | 6 | 39:34 | 5C Quiz (10 questions) |
| 19 | D5: Context Management - Confidence, Sampling & Provenance | 7 | 42:31 | 5D Quiz (11 questions) |
| 20 | Practice Exams | 3 | 08:20 | Practice Exam 1 - Warm-Up (60 questions); Practice Exam 2 - Moderate Difficulty (60 questions) |
| 21 | Bonus | 1 | 01:29 | – |

### 1. Welcome — 08:20

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 1 | Welcome to the Course | Lecture | 04:49 | ✓ |
| 2 | Quick Conversation About the Course | Lecture | 03:31 | ✓ |

### 2. D1: Agentic Architecture - Foundations — 42:42

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 3 | Agents, Workflows, and Chatbots — What's Actually Different | Lecture | 06:51 | ✓ |
| 4 | Tool Use as the Foundation of Agency | Lecture | 06:30 | ✓ |
| 5 | Perception, Reasoning, Action, and Observation | Lecture | 06:13 |  |
| 6 | Loop Control — Stopping, Iterating, and Escalating | Lecture | 08:02 |  |
| 7 | Quick Check-In | Lecture | 01:39 |  |
| 8 | When Workflows Outperform Agents | Lecture | 06:30 |  |
| 9 | Choosing the Right Architecture | Lecture | 06:57 |  |
| – | 1A Quiz | Quiz | 11 questions |  |

### 3. D1: Agentic Architecture - Task Decomposition & Planning — 40:47

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 10 | Breaking Complex Goals Into Actionable Subtasks | Lecture | 07:16 |  |
| 11 | Decomposition Patterns — Hierarchical, Sequential, and Parallel | Lecture | 07:33 |  |
| 12 | Sequential Pipelines — Design and Tradeoffs | Lecture | 07:00 |  |
| 13 | Parallel Execution — Fan-Out, Fan-In, and Synchronization | Lecture | 07:26 |  |
| 14 | Adaptive Planning — Updating the Plan Mid-Execution | Lecture | 05:19 |  |
| 15 | Handling Ambiguity and Incomplete Specifications | Lecture | 06:13 |  |
| – | 1B Quiz | Quiz | 12 questions |  |

### 4. D1: Agentic Architecture - Multi-Agent Orchestration — 52:39

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 16 | The Orchestrator Role — Directing, Delegating, and Aggregating | Lecture | 06:57 |  |
| 17 | Subagent Design — Scope, Authority, and Isolation | Lecture | 07:08 |  |
| 18 | Multi Agent Topology and Selection | Lecture | 08:39 |  |
| 19 | Designing Agent-to-Agent Message Schemas | Lecture | 07:07 |  |
| 20 | Handoff Protocols and Continuity Across Agents | Lecture | 07:29 |  |
| 21 | In-Context State vs. External Memory | Lecture | 07:50 |  |
| 22 | Session Continuity Across Turns and Failures | Lecture | 07:29 |  |
| – | 1C Quiz | Quiz | 15 questions |  |

### 5. D1: Agentic Architecture - Reliability & Human Oversight — 01:05:31

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 23 | Multi-Agent Cost and Fit | Lecture | 06:21 |  |
| 24 | Tool Errors, Reasoning Errors, and Environment Errors | Lecture | 06:28 |  |
| 25 | Error Detection — Identifying Failures Before They Cascade | Lecture | 07:11 |  |
| 26 | Retry Logic — When to Retry, When to Abort | Lecture | 07:26 |  |
| 27 | Fallback Chains and Graceful Degradation | Lecture | 07:03 |  |
| 28 | Why Prompts Are Not Sufficient for High-Stakes Paths | Lecture | 07:49 |  |
| 29 | Designing Programmatic Validation and Enforcement Layers | Lecture | 07:51 |  |
| 30 | Hook Lifecycle Events | Lecture | 07:44 |  |
| 31 | Interruption Points and Review Workflows | Lecture | 07:38 |  |
| – | 1D Quiz | Quiz | 16 questions |  |

### 6. D2: Tool Design & MCP - Tool Design Fundamentals — 01:06:21

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 32 | How Claude Selects Tools — The Role of Descriptions | Lecture | 05:56 |  |
| 33 | Writing Tool Descriptions That Route Correctly | Lecture | 05:23 |  |
| 34 | Designing Tool Input Schemas for Precision and Reliability | Lecture | 06:27 |  |
| 35 | Required vs. Optional Parameters, Enums, and Constraints | Lecture | 06:21 |  |
| 36 | Strict Tool Use and Valid Inputs | Lecture | 06:08 |  |
| 37 | Returning Useful Errors from Tools | Lecture | 07:05 |  |
| 38 | Tool Retry Logic and Partial Success Patterns | Lecture | 06:53 |  |
| 39 | Tool Scoping per Agent — Why Less Is More | Lecture | 05:42 |  |
| 40 | Selection Heuristics and Tool-Selection Failures | Lecture | 05:55 |  |
| 41 | Controlling Tool Selection | Lecture | 05:45 |  |
| 42 | Tool Search for Large Catalogs | Lecture | 04:46 |  |
| – | 2A Quiz | Quiz | 16 questions |  |

### 7. D2: Tool Design & MCP - Building MCP Servers — 51:16

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 43 | What MCP Is and Why It Exists | Lecture | 05:58 |  |
| 44 | Tools, Resources, and Prompts — The Three MCP Primitives | Lecture | 06:29 |  |
| 45 | Building Your First MCP Server in Python | Lecture | 07:37 |  |
| 46 | Defining and Exposing Tools via MCP | Lecture | 07:32 |  |
| 47 | Defining and Exposing Resources | Lecture | 08:24 |  |
| 48 | MCP Prompt Templates — Design and Use Cases | Lecture | 06:57 |  |
| 49 | Implementing MCP Clients and Connecting to Servers | Lecture | 08:19 |  |
| – | 2B Quiz | Quiz | 13 questions |  |

### 8. D2: Tool Design & MCP - MCP Production & Built-in Tools — 57:59

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 50 | STDIO Transport — Local Servers and Process Communication | Lecture | 06:21 |  |
| 51 | StreamableHTTP Transport — Remote Servers and Production Deployment | Lecture | 07:36 |  |
| 52 | Letting Servers Make LLM Calls Through the Client | Lecture | 07:12 |  |
| 53 | Notifications, Roots, and Progress Reporting | Lecture | 06:35 |  |
| 54 | Tool Boundaries, Access Scoping, and Least Privilege | Lecture | 07:25 |  |
| 55 | MCP in Production — Authentication, Versioning, and Reliability | Lecture | 08:49 |  |
| 56 | The Built-in Toolset — What Ships with Claude | Lecture | 07:01 |  |
| 57 | Choosing Built-in vs Custom — Boundaries and Tradeoffs | Lecture | 07:00 |  |
| – | 2C Quiz | Quiz | 15 questions |  |

### 9. D3: Claude Code - Architecture & Setup — 37:20

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 58 | What Claude Code Is and How It Works | Lecture | 07:13 |  |
| 59 | The Tool System — Reads, Bash, Edits, and Web Search | Lecture | 06:15 |  |
| 60 | Starting a Project — Setup, Onboarding Claude to a Codebase | Lecture | 07:54 |  |
| 61 | Adding and Managing Context Effectively | Lecture | 08:00 |  |
| 62 | Claude Code Permission Modes | Lecture | 07:58 |  |
| – | 3A Quiz | Quiz | 5 questions |  |

### 10. D3: Claude Code - CLAUDE.md Configuration — 50:41

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 63 | The Three-Level CLAUDE.md Hierarchy | Lecture | 06:50 |  |
| 64 | Load Order and Conflict Resolution | Lecture | 08:06 |  |
| 65 | Subdirectory CLAUDE.md Files and Scoped Instructions | Lecture | 06:43 |  |
| 66 | Excluding Files and Content | Lecture | 06:46 |  |
| 67 | Path-Scoped Rules for Conventions | Lecture | 06:38 |  |
| 68 | Writing Instructions Claude Follows | Lecture | 07:35 |  |
| 69 | Common CLAUDE.md Patterns for Real Teams | Lecture | 06:36 |  |
| 70 | Quick Check-In | Lecture | 01:27 |  |
| – | 3B Quiz | Quiz | 9 questions |  |

### 11. D3: Claude Code - Slash Commands, Skills & Subagents — 01:00:21

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 71 | Creating and Structuring Custom Slash Commands | Lecture | 05:44 |  |
| 72 | Command Design Patterns and Team Distribution | Lecture | 07:14 |  |
| 73 | What Skills Are and When to Build Them | Lecture | 05:54 |  |
| 74 | Authoring Agent Skills | Lecture | 06:22 |  |
| 75 | Creating and Configuring Custom Subagents | Lecture | 06:56 |  |
| 76 | Designing Subagents for Delegation | Lecture | 07:36 |  |
| 77 | Hook Lifecycle Events | Lecture | 07:15 |  |
| 78 | Plan Mode — When and Why to Plan First | Lecture | 06:54 |  |
| 79 | Iterating on a Plan — Approve, Edit, Re-Plan | Lecture | 06:26 |  |
| – | 3C Quiz | Quiz | 13 questions |  |

### 12. D3: Claude Code - Hooks, SDK & CI/CD — 21:02

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 80 | Real-World Hook Applications — Logging, Linting, Safety Nets | Lecture | 07:14 |  |
| 81 | The Claude Agent SDK — Session Control | Lecture | 06:14 |  |
| 82 | Claude Code in CI/CD Pipelines | Lecture | 07:34 |  |
| – | 3D Quiz | Quiz | 9 questions |  |

### 13. D4: Prompt Engineering - Writing Effective Prompts — 40:10

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 83 | Clarity, Specificity, and the Cost of Ambiguity | Lecture | 06:23 |  |
| 84 | Instruction Decomposition and Constraint Design | Lecture | 07:24 |  |
| 85 | The System Prompt — Purpose, Structure, and Best Practices | Lecture | 06:31 |  |
| 86 | Role Assignment, Persona Design, and Context Setting | Lecture | 07:49 |  |
| 87 | Using XML Tags to Structure Complex Prompts | Lecture | 06:27 |  |
| 88 | Document Structure Patterns for Multi-Part Tasks | Lecture | 05:36 |  |
| – | 4A Quiz | Quiz | 12 questions |  |

### 14. D4: Prompt Engineering - Advanced Prompting Techniques — 56:40

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 89 | Why Examples Work — Pattern Matching and Format Anchoring | Lecture | 06:44 |  |
| 90 | Designing High-Quality Few-Shot Examples | Lecture | 06:58 |  |
| 91 | Chain-of-Thought — Prompting for Visible Reasoning | Lecture | 06:50 |  |
| 92 | Extended Thinking — When and How to Use It | Lecture | 07:09 |  |
| 93 | Steering Model Output | Lecture | 07:37 |  |
| 94 | Temperature, top_p, and top_k Explained | Lecture | 07:15 |  |
| 95 | Designing Effective Multi-Turn Interactions | Lecture | 06:40 |  |
| 96 | Conversation State, Context Accumulation, Turn Management | Lecture | 07:27 |  |
| – | 4B Quiz | Quiz | 18 questions |  |

### 15. D4: Prompt Engineering - Structured Output & Evaluation — 01:15:29

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 97 | JSON Mode and Schema-Constrained Output | Lecture | 07:17 |  |
| 98 | Schema Design for Reliable Extraction | Lecture | 07:44 |  |
| 99 | Structured Outputs Limits | Lecture | 07:50 |  |
| 100 | Using Tool Definitions to Extract Structured Data | Lecture | 06:51 |  |
| 101 | Validation Loops and Hallucination Prevention | Lecture | 08:09 |  |
| 102 | Validation Gates and Retry Strategy | Lecture | 07:49 |  |
| 103 | Multi-Pass Review — When One Pass Is Not Enough | Lecture | 08:25 |  |
| 104 | Building a Prompt Evaluation Workflow | Lecture | 07:20 |  |
| 105 | Test Dataset Generation and Model-Based Grading | Lecture | 07:44 |  |
| 106 | Batch Processing at Scale | Lecture | 06:20 |  |
| – | 4C Quiz | Quiz | 13 questions |  |

### 16. D5: Context Management - The Context Window — 43:22

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 107 | How the Context Window Works — Tokens, Limits, and Tradeoffs | Lecture | 06:31 |  |
| 108 | Context Window Economics — Cost, Speed, and Quality | Lecture | 06:39 |  |
| 109 | Why Summaries Lose Facts | Lecture | 06:46 |  |
| 110 | Designing a Persistent Fact Block | Lecture | 06:09 |  |
| 111 | The Memory Tool for Persistence | Lecture | 05:10 |  |
| 112 | The Tool-Output Bloat Problem | Lecture | 06:13 |  |
| 113 | Trim Strategies — Filter, Summarize, Reference | Lecture | 05:54 |  |
| – | 5A Quiz | Quiz | 12 questions |  |

### 17. D5: Context Management - Multi-Agent Failure Modes — 40:30

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 114 | When to Escalate — Trigger Design | Lecture | 07:07 |  |
| 115 | The Handoff Payload — What the Next Actor Needs | Lecture | 06:40 |  |
| 116 | Where to Catch the Error — Local or Up the Stack | Lecture | 05:56 |  |
| 117 | Designing the Propagation Contract | Lecture | 07:37 |  |
| 118 | The Silent Bug — When 'Nothing' Is Ambiguous | Lecture | 06:26 |  |
| 119 | Disambiguation Patterns and Tool-Wrapper Discipline | Lecture | 06:44 |  |
| – | 5B Quiz | Quiz | 12 questions |  |

### 18. D5: Context Management - Cross-Session Knowledge & Coherence — 39:34

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 120 | The Scratchpad Pattern — A Durable Memory Slot | Lecture | 06:13 |  |
| 121 | Designing a Healthy Scratchpad — Hygiene and Limits | Lecture | 06:52 |  |
| 122 | Why Delegate Discovery to a Subagent | Lecture | 05:46 |  |
| 123 | Delegation Mechanics — Prompts, Returns, and Failure Modes | Lecture | 05:48 |  |
| 124 | Long-Conversation Coherence, Compaction, and Session Memory | Lecture | 08:52 |  |
| 125 | Server-Side Compaction | Lecture | 06:03 |  |
| – | 5C Quiz | Quiz | 10 questions |  |

### 19. D5: Context Management - Confidence, Sampling & Provenance — 42:31

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 126 | Per-Field Confidence — Beyond a Single Score | Lecture | 06:18 |  |
| 127 | Calibrating with a Validation Set | Lecture | 07:14 |  |
| 128 | Stratified Sampling — Why Random Misses What Matters | Lecture | 06:03 |  |
| 129 | Routing Low-Confidence Output Through a Review Queue | Lecture | 07:49 |  |
| 130 | Quick Check-In | Lecture | 01:19 |  |
| 131 | Claim-to-Source Mappings — Why Every Sentence Needs a Source | Lecture | 06:47 |  |
| 132 | Conflict Annotation — Surfacing Disagreement in Synthesis | Lecture | 07:01 |  |
| – | 5D Quiz | Quiz | 11 questions |  |

### 20. Practice Exams — 08:20

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 133 | Before First Practice Exam | Lecture | 02:53 |  |
| – | Practice Exam 1 - Warm-Up | Practice exam | 60 questions |  |
| 134 | After First Practice Exam | Lecture | 03:13 |  |
| – | Practice Exam 2 - Moderate Difficulty | Practice exam | 60 questions |  |
| 135 | Wrapping Up | Lecture | 02:14 |  |

### 21. Bonus — 01:29

| # | Item | Type | Length / size | Preview |
|---|---|---|---|---|
| 136 | BONUS | Lecture | 01:29 |  |

## What you'll learn

- Understand and apply agentic architecture & orchestration concepts including foundations of agentic systems and task decomposition and planning
- Evaluate multi-agent architecture in the context of agentic architecture & orchestration
- Understand and apply claude code configuration & workflows concepts including claude code fundamentals and claudemd configuration hierarchy
- Evaluate commands, skills, and subagents in the context of claude code configuration & workflows
- Understand and apply prompt engineering & structured output concepts including core prompt engineering and advanced prompting techniques
- Evaluate structured output and evaluation in the context of prompt engineering & structured output
- Understand and apply tool design & mcp integration concepts including tool design fundamentals and model context protocol foundations
- Evaluate advanced mcp and production in the context of tool design & mcp integration
- Understand and apply context management & reliability concepts including context window fundamentals and rag and retrieval patterns
- Evaluate cost optimization and reliability in the context of context management & reliability

## Requirements

- No specific prerequisites required. Some familiarity with CCA-F-related concepts is helpful but not mandatory — this course teaches everything from the ground up.

## Who this course is for

- Software engineers and developers who build with the Claude API and want to validate their architectural knowledge with Anthropic's official CCA-F certification.
- AI engineers and solutions architects designing agentic systems, multi-agent pipelines, or Claude Code workflows who want structured coverage of the full exam blueprint.
- Technical leads and staff engineers evaluating Claude for production use who want a deep understanding of context management, tool use, safety, and cost optimization.
- DevOps and platform engineers integrating Claude into CI/CD pipelines, developer tooling, or enterprise workflows who want to understand best practices at scale.
- Product engineers and technical PMs who work closely with Claude-powered features and want to understand the architectural tradeoffs behind agentic system design.
- Anyone preparing for the Anthropic CCA-F exam who wants a structured, instructor-led course covering all five exam domains with scenario-based practice questions.
