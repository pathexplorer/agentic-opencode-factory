# Stage 7: factory delegation — GO WITH CHANGES

Engineer currently delegates directly despite the shared rule. QA guidance
also risks treating passed gates as delivery. Preserve Fast-Track and the
three-retry limit. Make TechLead the only factory role that launches children,
with one outstanding assignment and an explicit return after every step.

- VERIFIED: [OpenCode V2 agents](https://opencode.ai/docs/agents) supports
  ordered `subagent` rules in Markdown, fresh child sessions and idle reports.
- VERIFIED: `container/factory-git.py` records delivery after publication.
  Keep the helper and its phase names unchanged.
- LIKELY: one shared sequence with role-specific instructions reduces drift.
  Permissions restrict launch targets; sequence still depends on the model.
  Highest risk is duplicate delivery, then concurrent writes. Stop for manual
  review on ambiguous progress or handoffs (Plan B).

Update the shared workflow, five roles and README. Verify permissions, both
routes, optional helper return, QA failure handling and completion offline.
No new daemon, runtime sequencing mechanism or provider changes.
