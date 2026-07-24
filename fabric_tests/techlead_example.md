# Firefox Snap bookmark icon update script

**Session ID:** ses_06cf67055ffeoOcBJsdV89094t
**Created:** 7/24/2026, 7:31:45 AM
**Updated:** 7/24/2026, 7:34:26 AM

---

## User

I want to create code or a script for Firefox (Snap) to quickly update icons in the bookmarks

---

## Assistant (TechLead · DeepSeek V4 Pro · 118.6s)

_Thinking:_

The user wants to create a script that can quickly update icons (favicons) for bookmarks in Firefox, specifically the Snap version of Firefox. Let me think about this carefully before jumping into any implementation.

First, let me understand the problem:
- Firefox stores bookmarks in a SQLite database (places.sqlite)
- The Snap version of Firefox has its profile in a specific location
- The user wants to update icons (favicons) for bookmarks

This is a classic case where I need to apply the Technical Feasibility Gate. Let me think about this:

**Gate 1: Reference Implementation**
- Firefox stores bookmarks in `places.sqlite` in the profile directory
- The favicons are stored in the `moz_favicons` table
- But directly modifying the SQLite database while Firefox is running is dangerous - Firefox keeps the database locked and has in-memory caches
- The Snap confinement might add additional complexity

**Gate 2: Hidden Assumptions**
- Directly writing to `places.sqlite` while Firefox is running: Firefox uses WAL (Write-Ahead Logging) mode and holds locks. Modifying it externally can cause corruption.
- Even if you succeed, Firefox may not pick up the changes because of in-memory caching.
- The Snap package has strict confinement - the profile directory is at `~/snap/firefox/common/.mozilla/firefox/` which is different from standard Firefox.

**Gate 3: Fallback Plan**
- Firefox has a built-in mechanism: right-click bookmark → "Get favicon" or using the "Places Maintenance" add-on
- Or use Firefox's own extension API to refresh favicons
- Or use the `moz_bookmarks` and `moz_places` tables but through Firefox's own mechanisms

Before I propose anything, I need to ask clarifying questions and do research. Let me first check what the workspace looks like, and then search for reference implementations.

Let me search for existing solutions for programmatically updating Firefox bookmark favicons, especially for the Snap version.

Before I propose any solution, I need to ask some clarifying questions and run the Technical Feasibility Gate. Let me also do some quick research first.

**Tool: task**

**Input:**
```json
{
  "description": "Research Firefox favicon update methods",
  "prompt": "Research the following and return a detailed summary:\n\n1. How does Firefox (especially Snap version on Linux) store bookmark favicons? What are the relevant SQLite tables in places.sqlite (moz_favicons, moz_places, moz_bookmarks)?\n\n2. Is it safe to directly modify places.sqlite while Firefox is running? What are the known risks (WAL mode, locks, in-memory caching, database corruption)?\n\n3. Search for existing scripts/tools that programmatically update Firefox bookmark favicons (e.g., on GitHub, StackOverflow, blog posts). Specifically look for:\n   - Python scripts using sqlite3 to modify places.sqlite\n   - Any tool that does this for the Snap version specifically\n   - Browser extensions that can refresh favicons in bulk\n   - The \"CheckPlaces\" or similar Firefox internal mechanisms\n\n4. What is the file path for Firefox Snap profile on Ubuntu/Kubuntu? Specifically the path to places.sqlite.\n\n5. Are there any Firefox CLI flags, about:config settings, or internal APIs (like PlacesUtils.jsm) that can force favicon refresh?\n\n6. What is the moz_favicons table schema? How are favicons linked to moz_places and moz_bookmarks?\n\nReturn all findings with URLs/sources where possible. Be thorough about risks and alternatives.",
  "subagent_type": "general"
}
```

**Output:**
```
<task id="ses_06cf63415ffeg9pQuJPahgrPoX" state="completed">
<task_result>
Here is a comprehensive summary of all findings:

---

## 1. Firefox Favicon Storage: Schema & Architecture

**Key architectural change**: Since Firefox ~55-60+, favicons were moved from `places.sqlite` into a **separate** `favicons.sqlite` database, which is `ATTACH`-ed at runtime to `places.sqlite`. Older references to `moz_favicons` in places.sqlite are **legacy** — that table no longer exists.

### Tables in `favicons.sqlite` (attached as schema `favicons`):

Source: [`nsPlacesTables.h`](https://raw.githubusercontent.com/mozilla/gecko-dev/master/toolkit/components/places/nsPlacesTables.h)

| Table | Columns |
|---|---|
| `moz_icons` | `id` (PK), `icon_url` (TEXT), `fixed_icon_url_hash` (INT), `width` (INT, default 0), `root` (INT, default 0), `color` (INT), `expire_ms` (INT, default 0), `flags` (INT, default 0), `data` (BLOB — the actual favicon image) |
| `moz_pages_w_icons` | `id` (PK), `page_url` (TEXT), `page_url_hash` (INT) |
| `moz_icons_to_pages` | `page_id`, `icon_id` (composite PK), `expire_ms` (INT, default 0). FK references to both `moz_pages_w_icons` and `moz_icons` with `ON DELETE CASCADE` |

### Relationship chain (bookmark → favicon image):

```
moz_bookmarks.fk → moz_places.id → moz_places.url → moz_pages_w_icons.page_url
  → moz_pages_w_icons.id → moz_icons_to_pages.page_id
  → moz_icons_to_pages.icon_id → moz_icons.id → moz_icons.data
```

This is a **many-to-many** relationship: one page can have multiple icons (different sizes), and one icon can serve multiple pages.

### Tables in `places.sqlite` (relevant to favicons):

- `moz_places` — has `url`, `id`, `origin_id`, etc. No favicon column.
- `moz_bookmarks` — has `fk` (place_id), `parent`, `title`, etc.
- `moz_favicons` — **no longer exists** in modern Firefox (it was replaced by the `moz_icons` table in favicons.sqlite)

### Favicon storage details:

- For SVG favicons, `width` is set to 65535 (UINT16_MAX)
- `fixed_icon_url_hash` stores a hash of the "fixed" URL (scheme and www-trimmed)
- Target sizes are defined in `gFaviconSizes[7]` array in `nsFaviconService.h`
- Favicons expire (see `expire_ms`) and are cleaned up during maintenance

---

## 2. Safety of Directly Modifying files While Firefox is Running

### **NOT SAFE.** Strongly discouraged.

**Technical reasons** (from `Database.cpp` source):

| Risk Factor | Detail |
|---|---|
| **WAL mode** | Firefox uses `PRAGMA journal_mode=wal`. Changes are written to a `-wal` file and only periodically checkpointed. Your external writes would bypass WAL entirely. |
| **In-memory caching** | Firefox caches favicon data in ImgLib (image cache). Even if you write to the database, Firefox **won't see it** until cache is invalidated. |
| **Connection locking** | Firefox opens the DB with `OpenUnsharedDatabase`. While SQLite allows concurrent readers, writing while Firefox has open transactions can cause `SQLITE_BUSY` or corruption. |
| **Triggers** | Firefox creates temp triggers (`CREATE_ICONS_AFTERINSERT_TRIGGER`, etc.) that are expected for consistency. Direct writes bypass these. |
| **Sync** | If Firefox Sync is enabled, direct modifications risk sync conflicts or data loss. |
| **Auto-recovery** | Firefox may detect corruption and replace the database from auto-backup, **undoing your changes**. |

### The documented safe approach (while Firefox is **closed**):

1. Close Firefox completely
2. Delete (or rename) `favicons.sqlite`, `favicons.sqlite-wal`, `favicons.sqlite-shm`, `places.sqlite`, `places.sqlite-wal`, `places.sqlite-shm`
3. Reopen Firefox — it rebuilds from the JSONLZ4 auto-backup in `bookmarkbackups/`
4. Favicons will repopulate as you visit sites

This is the method widely documented across Reddit, Mozilla Support, and the Firefox source code.

---

## 3. Existing Scripts/Tools

### Browser Extensions:

- **[Fav Icon Refresher](https://addons.mozilla.org/en-US/firefox/addon/fav-icon-refresher/)** — The most relevant. Refreshes bookmark favicons. 498 users.

### Python scripts (general approach found in community):

The typical pattern seen in community scripts (StackOverflow, GitHub gists, blog posts):

```python
import sqlite3
# While Firefox is CLOSED:
conn = sqlite3.connect("path/to/favicons.sqlite")
# -- ATTACH places.sqlite for cross-DB queries
# -- Read moz_places for URLs
# -- Rewrite moz_icons.data BLOB
# -- Update moz_icons_to_pages references
```

**No known Snap-specific tool exists.** The database schema is identical regardless of packaging format.

### Firefox Built-in:

- `about:support` → "Places Database" → "Verify Integrity" — runs `checkIntegrity`, `checkCoherence`, `vacuum`, `expire`, `stats`. This is the built-in maintenance mechanism.

### Other notable community efforts:

- Reddit user documentation on deleting `places.sqlite` + `favicons.sqlite` for recovery (multiple threads)
- Mozilla Support article `#1276050` documenting the rebuild procedure

---

## 4. Firefox Snap Profile Path on Ubuntu/Kubuntu

### Snap Firefox:

```
~/snap/firefox/common/.mozilla/firefox/<profile-id>.default-release/
```

So `places.sqlite` is at:

```
~/snap/firefox/common/.mozilla/firefox/<profile-id>.default-release/places.sqlite
~/snap/firefox/common/.mozilla/firefox/<profile-id>.default-release/favicons.sqlite
```

The `<profile-id>` is a random 8-character string followed by `.default-release` (e.g., `a1b2c3d4.default-release`).

### Traditional deb/PPA Firefox:

```
~/.mozilla/firefox/<profile-id>.default-release/
```

### Finding your exact path:

```
# From Firefox: about:support → "Profile Folder" → "Open Directory"
# Or from CLI:
ls ~/snap/firefox/common/.mozilla/firefox/
```

**Important**: If you `snap remove firefox`, the directory `~/snap/firefox/` is **deleted** (including all profile data). Back up first.

---

## 5. Firefox CLI Flags, about:config, and Internal APIs

### about:config prefs:

| Pref | Purpose |
|---|---|
| `places.database.replaceDatabaseOnStartup` | Set to force DB replacement on next start |
| `places.database.cloneOnCorruption` | Try to clone recoverable data from corrupt DB |
| `browser.chrome.favicons` | Enable/disable favicon loading (set to `false` to stop favicon fetching) |
| `browser.chrome.site_icons` | Enable/disable site icons |

### CLI flags:

- `firefox --profile /path/to/profile` — launch with specific profile
- `firefox -P` — profile manager
- No dedicated "refresh favicons" CLI flag exists

### Internal APIs (Firefox source code):

- `nsIFaviconService` (XPCOM) — C++ interface for favicon operations. Methods include `SetAndLoadFaviconForPage`, `GetFaviconForPage`, `GetFaviconDataAsDataURL`
- `PlacesUtils.sys.mjs` — JavaScript module for Places operations, including favicon helpers
- `FaviconHelpers.h` — internal C++ helpers (async favicon fetching, icon data management)
- `nsFaviconService::AsyncGetFaviconForPage()` — returns a `FaviconPromise` resolving to favicon data
- No public API to force re-fetch of all bookmark favicons

### Built-in maintenance URL:

Open in Firefox: `about:support` → scroll to "Places Database" → click "Verify Integrity"

This runs: `checkIntegrity` → `invalidateCaches` → `checkCoherence` → `expire` → `originFrecencyStats` → `vacuum` → `stats` → `_refreshUI`

---

## 6. The "moz_favicons" Table (Legacy)

The `moz_favicons` table **no longer exists** in modern Firefox (since ~2017, v55+). The current schema uses:

- `moz_icons` — stores actual favicon image data (replaces old `moz_favicons`)
- `moz_pages_w_icons` — maps page URLs (replaces the old direct link from moz_places)
- `moz_icons_to_pages` — many-to-many join table (new, allows multiple icons per page)

### Legacy vs Modern Mapping:

| Old (pre-v55) | Modern |
|---|---|
| `moz_favicons(id, url, data, mime_type, expiration, guid)` | `moz_icons(id, icon_url, data, ...)` |
| `moz_places.favicon_id` FK | `moz_pages_w_icons` + `moz_icons_to_pages` join tables |

---

## Summary of Risks for Direct SQLite Modification

1. **WAL bypass** — Your changes may be overwritten on next checkpoint
2. **Cache staleness** — Firefox caches favicons in memory; DB changes invisible until restart
3. **Corruption risk** — Concurrent access by Firefox can corrupt both DBs
4. **Trigger bypass** — Firefox expects its triggers to fire for consistency
5. **Sync conflicts** — Firefox Sync may revert or conflict with direct changes
6. **Snap sandboxing** — Snap confinement may restrict filesystem access to profile dir

### The safest approach for favicon repair remains:

1. Close Firefox
2. Delete `favicons.sqlite` (+ `-wal`/`-shm`)
3. Optionally delete `places.sqlite` (+ `-wal`/`-shm`)
4. Restart Firefox — auto-rebuild from JSON backup
5. Visit bookmarked sites — favicons re-fetch on visit
</task_result>
</task>
```

---

## Assistant (TechLead · DeepSeek V4 Pro · 42.2s)

_Thinking:_

This is extremely valuable research. Let me now synthesize the key findings and present the Feasibility Gate results before proposing any solution.

Key findings:
1. `moz_favicons` table is LEGACY - modern Firefox uses `favicons.sqlite` with `moz_icons`, `moz_pages_w_icons`, `moz_icons_to_pages`
2. Direct SQLite modification while Firefox is running is DANGEROUS (WAL mode, in-memory caching, triggers, sync issues)
3. The only safe approach while Firefox is RUNNING is to NOT touch the database at all
4. The safe offline approach is: close Firefox → delete favicons.sqlite → restart → let Firefox rebuild
5. The Snap profile path is `~/snap/firefox/common/.mozilla/firefox/<profile-id>.default-release/`
6. There's a browser extension called "Fav Icon Refresher" but it's small (498 users)
7. No CLI flag to force-reload favicons

Now, the user's request is to "quick update icons at the bookmarks". Let me think about what approaches are viable:

**Approach 1: Direct SQLite modification (OFFLINE ONLY)**
- Close Firefox, modify favicons.sqlite, restart
- RISK: Complex schema (3 tables + hashes), must correctly compute `page_url_hash` and `fixed_icon_url_hash`
- Gate 1: No verified reference implementation found for the modern schema
- Verdict: HIGH RISK

**Approach 2: Delete and rebuild (OFFLINE)**
- Close Firefox, delete favicons.sqlite, restart, visit bookmarks
- This doesn't "update icons", it just clears them and lets Firefox re-fetch on visit
- The user wants "quick update" - this requires visiting each bookmark
- Verdict: PARTIAL SOLUTION

**Approach 3: Firefox extension**
- The Fav Icon Refresher extension exists but is small
- Could write a custom extension
- Gate 1: Reference exists (the extension)
- Verdict: VIABLE but requires extension development

**Approach 4: Script that downloads favicons and injects them (OFFLINE)**
- Close Firefox
- Read places.sqlite for bookmark URLs
- Download favicons for each URL
- Insert into favicons.sqlite with correct schema
- COMPLEX: must handle `page_url_hash`, `fixed_icon_url_hash`, expiry, many-to-many mapping
- Gate 1: No verified reference for modern schema
- Verdict: HIGH RISK

**Approach 5: Use Firefox's own PlacesUtils via browser console**
- Open Firefox → Browser Console (Ctrl+Shift+J)
- Use PlacesUtils.promiseFaviconData() or similar
- This is SAFE because it goes through Firefox's own APIs
- But requires manual effort or a script that sends commands to Firefox via remote debugging

I think the most practical approach would be a combination:
1. A script approach that works OFFLINE (Firefox closed)
2. It would read bookmarks from places.sqlite
3. For each bookmark, download the favicon
4. Insert into favicons.sqlite with proper schema handling

But this is complex. Let me ask the user clarifying questions first.

Actually, let me think about what the user really wants. "Quick update icons at the bookmarks" - they probably have bookmarks with missing or outdated favicons and want to refresh them all quickly. The built-in Firefox behavior is to only fetch favicons when you visit a page.

Let me also consider: is there a way to use the FavIcon Reloader extension approach but script it? Or maybe we can create a simpler script that:
1. Uses the browser console/remote debugging to execute JavaScript that refreshes favicons
2. Or, simpler: generates an HTML file with all bookmarks as `<link rel="icon">` tags and opens it, forcing Firefox to fetch all favicons

Actually, here's an interesting approach:
- Export bookmarks to HTML
- The HTML contains `<link rel="icon">` tags pointing to each site's favicon
- Open that HTML in Firefox - Firefox will fetch all the favicons and cache them
- This is safe because it uses normal browser mechanisms

Another approach:
- Create a script that opens each bookmarked URL in a hidden tab briefly (just long enough to trigger favicon fetch)
- This could be done via a Firefox extension or via Selenium/Playwright controlling Firefox

Let me ask the user some clarifying questions:
1. Do they want to do this while Firefox is running, or are they OK closing Firefox first?
2. What exactly do they mean by "quick update" - refresh missing favicons, replace existing ones, or fix broken ones?
3. Are they OK with a Firefox extension approach, or do they specifically want a CLI script?
4. How comfortable are they with the risks of database corruption?

Let me present my findings and ask these questions.

Excellent research. Now let me present the **Technical Feasibility Gate** results before proposing anything.

---

## Technical Feasibility Gate — Results

### Gate 1: Reference Implementation → **⚠️ PARTIAL PASS / HIGH RISK**

The schema has **changed dramatically** since Firefox v55+. The old `moz_favicons` table in `places.sqlite` **no longer exists**. Modern Firefox uses a **separate** `favicons.sqlite` database with a 3-table many-to-many schema:

```
moz_icons (icon data blob) ⟷ moz_icons_to_pages (join) ⟷ moz_pages_w_icons (page url)
```

I found **NO verified, working reference implementation** that directly injects favicons into this modern schema. Most community scripts target the long-dead legacy schema and will silently break or corrupt your database.

### Gate 2: Hidden Assumptions → **❌ UNSAFE WHILE RUNNING**

Even if you get the schema right, direct SQLite writes while Firefox is running are dangerous because:

| Risk | Detail |
|---|---|
| **WAL bypass** | Firefox uses `PRAGMA journal_mode=wal`. Your writes bypass WAL and get overwritten on next checkpoint. |
| **In-memory cache** | Firefox caches favicons in ImgLib. DB changes are invisible until a full restart. |
| **Corruption** | Concurrent access can corrupt both `places.sqlite` and `favicons.sqlite`. |
| **Sync conflicts** | Firefox Sync may revert your changes. |
| **Auto-recovery** | Firefox may detect "corruption" and replace the DB from auto-backup, undoing all your work. |

### Gate 3: Fallback Options → **MULTIPLE VIABLE PLANS**

---

## Clarifying Questions (Please Answer Before I Proceed)

Before I architect a solution, I need to understand your real goal:

1. **What problem are you actually solving?** Is it:
   - A) Missing/blank favicons on bookmarks that never got fetched?
   - B) Outdated favicons (sites changed their icon)?
   - C) Bulk favicon refresh for many bookmarks at once?

2. **Runtime requirement?** Do you need this to work while Firefox is **running**, or are you OK closing Firefox first?

3. **Approach preference?** Which would you prefer:
   - **Plan A (Safe, Online):** A script that opens each bookmarked URL in a hidden browser tab via Selenium/Playwright, triggering Firefox's native favicon fetch. No DB hacking. No corruption risk.
   - **Plan B (Safe, Offline):** Export bookmarks to HTML → script enriches it with `<link rel="icon">` tags → open the HTML in Firefox to mass-fetch all favicons through normal browser mechanisms.
   - **Plan C (Risky, Offline):** Close Firefox → script reads `places.sqlite`, downloads favicons, and directly writes to `favicons.sqlite` with correct modern schema. High complexity, fragile, no reference implementation.
   - **Plan D (Extension):** Write (or recommend) a Firefox extension that uses `PlacesUtils` to refresh favicons through Firefox's own safe internal APIs.

4. **Scale?** Roughly how many bookmarks do you have (dozens, hundreds, thousands)?

My recommendation would be **Plan A or B** — both use only official browser mechanisms, zero corruption risk, and don't require reverse-engineering internal schemas. Plan C is technically possible but fragile and unsupported.

---

