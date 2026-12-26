---
id: D-0001
title: Give each factory project a dedicated directory and bind-mount only that project
date: 2026-12-26
status: accepted
session: ses_d4e0cb92fffe5yDFo2Iau3wRDD
supersedes: none
superseded_by: none
scope: [bin/autoopencode, README.MD]
revisit_if: "The user needs autonomous work performed in place on the original repository or wants cheap derivative copies via Git worktrees"
---

## Context

The previous launcher bind-mounted the directory it was invoked from. Autonomous agents write
to `/workspace` immediately, so any mistake lands on the host project in place. The user
framed the factory as a production space: "Фабрика це і є фабрика, а не виїздна бригада", and
asked whether results survive container removal.

## Decision

Projects are created or imported into `~/Factory/projects/<name>` and only that directory is
mounted at `/workspace`: `new` creates an empty directory, `from` clones a local Git repo
without hardlinks or remotes, `clone` imports an HTTPS URL, `resume` reopens an existing
directory. The original source project stays outside the container.

## Alternatives

### Bind-mount the caller's current directory

**Rejected because:** the factory would operate directly on the user's live project, mixing
raw input and finished output; the user explicitly rejected running agents over old projects
by hand.

**Revisit if:** the workflow becomes strictly read-only review or the user asks for in-place
maintenance on the original checkout.

### Use Git worktrees of the original repository

**Rejected because:** imports are meant to produce an independent clone with no upstream
remote, so the original project is untouched and cannot be pushed back accidentally.

**Revisit if:** full clones become too expensive for large repositories and a clean
separation mechanism other than worktrees is unavailable.

## Consequences

Import requires committed HEAD from a trusted repository; uncommitted work is excluded
(`README.MD:122-127`). A failed import can leave a hidden `.import.*` directory for manual
review (`bin/autoopencode:165-177`). `resume` never replays a conversation.

## Evidence (path:line / commit / quote)

- `bin/autoopencode:59-64` defines `production=$HOME/Factory/projects` and `project=$production/$name`.
- `bin/autoopencode:163-179` implements `new` and the `from|clone` staging import.
- `bin/autoopencode:186-190` mounts `-v "$project:/workspace:rw"` only.
- `README.MD:210-218` documents persistent storage; transcript quote: "The original project remains outside the container. This eliminates the need for Git worktrees and significantly simplifies recovery and isolation."
