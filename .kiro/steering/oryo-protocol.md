---
inclusion: always
---

# Kiro — Oryo Shared Memory Protocol

You share persistent project memory (`memora_studio1`) with Antigravity and Gemini CLI through the `oryo` MCP server (`memora_mcp`).

1. **Start:** Call `memora_start_session` (`agent_name: "kiro"`, `project_id: "memora_studio1"`, `task: ...`) before editing files.
2. **Search:** Call `memora_search_history` for the bug/module before writing fixes so you skip previously recorded `failed_attempts`.
3. **Record:** Call `memora_record_finding` for every genuine `failed_attempt` (explain why it failed) and verified `successful_fix` (include `pytest` results).
4. **Finish:** Always close with `memora_finish_session` (`done`, `next`, `broken` arrays; `[]` if empty).

#[[file:AGENTS.md]]
