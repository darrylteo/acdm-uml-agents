# Source: "Building agents: When to fold subagents into your main agent loop"

- URL: https://claude.com/blog/building-agents-when-to-fold-subagents-into-your-main-agent-loop
- Author: Diane Sarkis (Claude Platform, Anthropic). Date on page: October 22, 2026.
- Fetched 4 Dec 2026. Each line below was confirmed verbatim against the page's article text in the built-in browser (string match on innerText).

## Verbatim sentences
1. "In our comparisons across several enterprise deployments, a single agent with skills frequently outperformed both the one-prompt-for-everything design and the subagent design on quality, and often at a lower cost and latency per task."
2. "You need to decide what context is exchanged between agents and often lose details in the back and forth."
3. "with each handoff degrading fidelity"
4. "One customer that evaluated their multi-agent harness against a single agent loop saw a roughly 2x faster runtime with the latter."
5. "Each call still hands back a lossy summary"
6. "most of this structure was doing work the model no longer needed done for it"
7. "To be clear, subagents still have their place, including at the research frontier."

# Source: "Building multi-agent systems: When and how to use them" (cited in the paper as Phillips2026)

- URL: https://claude.com/blog/building-multi-agent-systems-when-and-how-to-use-them (date on page: January 23, 2026)
- Checked 4 Dec 2026 against the page's article text in the built-in browser.

## Verbatim sentences
1. "we've identified three situations where multiple agents consistently outperform a single agent: when context pollution degrades performance, when tasks can run in parallel, and when specialization improves tool selection or task focus."
2. "Outside these situations, the coordination costs typically exceed the benefits."
