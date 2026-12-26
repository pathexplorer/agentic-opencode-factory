---
id: D-0002
title: Isolate factory credentials in a private factory data store
date: 2026-12-26
status: accepted
session: ses_d4e0cb92fffe5yDFo2Iau3wRDD
supersedes: none
superseded_by: none
scope: [bin/autoopencode, README.MD]
revisit_if: "OpenCode adds supported offline credential export/import or the user wants one shared login across host and factory"
---

## Context

OpenCode stores authentication and sessions under `~/.local/share/opencode`. Sharing that
directory with the factory would expose the host's session data and credentials to autonomous
containers. The user asked how to initialize the OpenAI subscription and whether copying the
token is enough.

## Decision

The factory owns private storage at `~/.local/share/opencode-factory/data` (mode 700), mounted
into the container at `/home/vscode/.local/share/opencode`. Authentication is performed inside
a container via `autoopencode setup`, never by copying host credential files.

## Alternatives

### Mount the host's `~/.local/share/opencode` directory

**Rejected because:** the hosted directory holds the user's sessions and provider credentials;
sharing it would let autonomous agents read or corrupt personal OpenCode state.

**Revisit if:** the user explicitly accepts shared storage and the factory runs without
autonomous code execution.

### Copy the OAuth authentication record into the factory store

**Rejected because:** per the session analysis, an access token alone grants only temporary
access, and copying the whole record "could introduce conflicts when either installation
refreshes its credentials."

**Revisit if:** OpenCode introduces a documented multi-install credential-sharing mechanism.

## Consequences

Each profile needs its own interactive `setup` run (`bin/autoopencode:154-161`). Storage mode
700 is enforced on every non-doctor run (`bin/autoopencode:110-128`). `doctor` checks
availability without printing account details (`README.MD:96-99`).

## Evidence (path:line / commit / quote)

- `bin/autoopencode:61-64` sets `root=$HOME/.local/share/opencode-factory`, `data=$root/data`.
- `bin/autoopencode:126-128` requires mode 700 ownership on factory directories.
- `bin/autoopencode:138` mounts `-v "$data:$home/.local/share/opencode:rw"`.
- `README.MD:210-233` documents the storage table and isolation claims.
- Transcript: "Copying the complete authentication record could introduce conflicts when either installation refreshes its credentials."
