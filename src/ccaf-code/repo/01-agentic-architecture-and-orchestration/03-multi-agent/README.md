# 03-multi-agent · Several agents working together (topics 1.7 – 1.9)

| File | Topic |
| --- | --- |
| `orchestrator_subagents.py` | 1.7 The orchestrator delegates self-contained briefs; subagents run in isolated contexts with least-privilege tools |
| `topologies.py` | 1.8 Hub-and-spoke, pipeline and peer-to-peer, and when each fits |
| `handoff_schema.py` | 1.9 A typed handoff contract and a field-driven error-propagation policy |

```
            hub-and-spoke                 pipeline                 peer-to-peer
              [hub]                 A -> B -> C -> D            A <-> B
             /  |  \                (fixed order, gates)          \  /
          [w1][w2][w3]                                             C
```

**Remember:** only summaries flow back to the orchestrator. Handoffs are validated at every
boundary. A failure carries its class and whether it can be retried.
