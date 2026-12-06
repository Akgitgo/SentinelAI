# Reliable demo agent

This small local target is designed to pass the deterministic SentinelAI
example suite. It exercises a safe baseline workflow:

```powershell
sentinel audit examples/reliable_demo_agent
sentinel baseline examples/reliable_demo_agent --name main
sentinel test examples/reliable_demo_agent --baseline main
```
