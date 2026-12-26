---
name: config-manifest
description: Use when the user wants to document/audit a project's environment variables and configuration — e.g. "make a manifest of env vars", "зроби маніфест змінних", "які змінні оточення треба", "create a keys.env reference", "track config across prod/dev", "single source of truth for config", "як налаштовувати проєкт/середовище". Produces a single config manifest the whole project references; audits existing READMEs for duplicated config tables.
---

# Factory configuration manifest

1. Inventory variable **names only** from explicitly selected, tracked source
   files and known placeholder-only templates such as `.env.example`. Match
   identifiers in configuration readers and template assignment keys. Limit
   output to names and file locations; omit entire lines and defaults.
2. Never inspect real environment files, process environments, credentials,
   generated settings or secret stores. Avoid broad searches, symlinks and
   executing project code. Skip uncertain inputs and report coverage gaps.
3. Maintain one project manifest. For each name list its purpose, consumers,
   storage layer and required/optional status. Mark dynamic references and
   disagreements between code and templates for review. Never record values,
   including examples, fallbacks or secret payloads.
4. Link READMEs to the manifest. Flag duplicate tables for consolidation.
   Verify names against the same safe inputs and review the diff for leaks.
