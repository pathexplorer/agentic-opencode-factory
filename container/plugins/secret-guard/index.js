import { lstatSync, realpathSync, readFileSync, statSync } from "node:fs"
import { homedir } from "node:os"
import { resolve } from "node:path"

const message = "Credential access blocked by factory secret guard."
const workflowMessage = "Operation blocked by factory workflow guard."
// These V2 tools can act outside the current role through another session,
// worktree, or scheduled job. They do not all assert a permission action.
const indirectTools = new Set([
  "execute",
  "opencode_session_create", "opencode_session_interrupt", "opencode_session_move",
  "opencode_session_prompt", "opencode_session_rename",
  "opencode_worktree_create", "opencode_worktree_remove",
  "automation_create", "automation_delete", "automation_pause",
  "automation_resume", "automation_update",
])
const data = /(?:^|\/)\.local\/share\/opencode(?:\/|$)/i
const sensitive = [
  /^(?:\.ssh|\.aws|\.docker|\.gnupg|\.netrc|\.pgpass|\.npmrc|\.pypirc|\.git-credentials|\.envrc)$/i,
  /^(?:.*\.env|\.?secrets?|credentials?|auth\.json|id_(?:rsa|dsa|ecdsa|ed25519))(?:\..*)?$/i,
  /\.(?:pem|key|p12|pfx|jks|keystore|ppk)$/i,
  /(?:api[_-]?key|secret[_-]?key|access[_-]?token)/i,
]

function protectedPath(path) {
  return data.test(path) || path.split("/").some(part =>
    part !== ".env.example" && sensitive.some(pattern => pattern.test(part)))
}

const signatures = [
  /-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----/,
  /\bAKIA[0-9A-Z]{16}\b/,
  /\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{20,}/,
  /\b(?:xox[baprs]-|[sr]k_live_)[\w-]{10,}/,
  /\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}/,
]
const assignment = /\b(?:\w+_)?(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|private[_-]?key)\b["']?\s*[:=]\s*["']?([\w/+.-]{12,})/gi

function sensitiveText(path) {
  const stat = statSync(path)
  if (!stat.isFile() || !stat.size || stat.size > 256 * 1024) return false
  const text = readFileSync(path, "utf8")
  if (text.includes("\0")) return false
  if (signatures.some(pattern => pattern.test(text))) return true
  for (const [, value] of text.matchAll(assignment)) {
    if (path.endsWith("/.env.example") &&
        /^(?:your[-_]|replace[-_]?me|placeholder|example|dummy|x+$)/i.test(value)) continue
    return true
  }
  return false
}

function targetPath(value, base) {
  return resolve(base, value.replaceAll("\\", "/").replace(/^~(?=\/|$)/, homedir()))
}

function target(value, base, scan = false) {
  if (typeof value !== "string" || !value) return false
  const path = targetPath(value, base)
  if (protectedPath(path)) return true
  try {
    const actual = realpathSync(path)
    return protectedPath(actual) || (scan && sensitiveText(actual))
  } catch (error) {
    // New files and search patterns need not exist.
    return scan && error.code !== "ENOENT"
  }
}

function linkedMutation(value, base) {
  if (typeof value !== "string" || !value) return false
  // Do not let normalization hide a parent link or interpret an ambiguous separator.
  if (value.includes("\\") || value.split("/").includes("..")) return true
  const path = targetPath(value, base)
  let prefix = ""
  for (const part of path.split("/").slice(1)) {
    prefix += `/${part}`
    try {
      const stat = lstatSync(prefix)
      if (stat.isSymbolicLink() || (prefix === path && stat.isFile() && stat.nlink > 1)) return true
    } catch (error) {
      // Earlier parents were checked. A missing component permits normal file creation.
      return error.code !== "ENOENT"
    }
  }
  return false
}

function shell(command, base) {
  if (/\bprintenv\b|(?:^|[;&|\n])\s*(?:env|set)\s*(?:$|[;&|>\n])|\$\{?\w*(?:KEY|TOKEN|SECRET|PASSW(?:OR)?D)/i.test(command)) return true
  // Inspect literal references, including quoted paths and --option=value.
  const plain = command.replace(/\\\n|\\|['"]/g, "").replaceAll("${HOME}", homedir())
  return plain.split(/[\s;&|<>()=`:,]+/).some(word => target(word, base))
}

function blockReason(action, input, base, checkLinks = false) {
  const args = typeof input === "string" ? { path: input } : input
  const paths = [args.path, args.filePath, args.file, args.directory, args.workdir]
  if (action === "glob" || action === "grep") paths.push(args.pattern, args.include)
  if (action === "patch" || action === "apply_patch") {
    const patch = typeof input === "string" ? input : args.patchText ?? args.patch ?? args.input ?? ""
    const destinations = [...patch.matchAll(/^\*\*\* (?:Add File|Update File|Delete File|Move to):[ \t]?([^\r\n]+)/gm)]
    if (checkLinks && !destinations.length) return workflowMessage
    for (const [, path] of destinations) {
      paths.push(path.trim())
      if (checkLinks && path !== path.trim()) paths.push(path)
    }
  }
  if (action === "shell" || action === "bash" || action === "execute") {
    const command = typeof input === "string" ? input : args.command ?? args.code ?? ""
    if (target(args.workdir, base) || shell(command, resolve(base, args.workdir ?? "."))) return message
    return
  }
  if (paths.some(path => target(path, base, action === "read"))) return message
  if (checkLinks && ["write", "edit", "patch", "apply_patch"].includes(action) &&
      paths.some(path => linkedMutation(path, base))) {
    return workflowMessage
  }
}

// V2 path wildcards can span '/', including when they occur in a basename.
// Check the actual basename for QA and use the same path class for oc-fix.
function qaPath(path) {
  const parts = path.split("/")
  const name = parts.pop()
  return parts.some(part => ["test", "tests", "fabric_tests", "docs"].includes(part)) ||
    /^(?:test_.*\.py|.*_test\.py|.*\.(?:test|spec)\..*|README(?:\..*)?|readme(?:\..*)?|\.env\.example)$/.test(name)
}

const qaExcluded = /^(?:approved_spec\.md|implementation_plan\.md|AGENTS\.md|CLAUDE\.md|pyproject\.toml|uv\.toml|uv\.lock|requirements(?:[._-].*)?\.txt|setup\.(?:py|cfg)|Pipfile(?:\.lock)?|poetry\.lock|package(?:-lock)?\.json|pnpm-(?:lock\.yaml|workspace\.yaml)|yarn\.lock|bun\.lockb?|Cargo\.(?:toml|lock)|go\.(?:mod|sum)|Dockerfile(?:\..*)?|(?:docker-)?compose\.(?:yaml|yml)|Makefile|\.git(?:ignore|attributes|modules)|\.envrc|ruff\.toml|\.ruff\.toml|mypy\.ini|\.pre-commit-config\.yaml)$/

// Permit one command with literal words; V2 still decides which commands the
// current role can run. Quotes can group paths and commit messages.
const literalWord = /HEAD\^\{tree\}|[a-zA-Z0-9_./:=+-]+|"[^"\\$`\x00-\x1f]*"|'[^'\x00-\x1f]*'/
const plainCommand = new RegExp(`^[ \\t]*(?:${literalWord.source})(?:[ \\t]+(?:${literalWord.source}))*[ \\t]*$`)

function permittedShell(input, base) {
  const { command, workdir, background } = input
  if (typeof command !== "string" || /[\r\n]/.test(command) || !plainCommand.test(command) ||
      background || (workdir !== undefined && workdir !== "." && workdir !== base)) return false

  const [tool, marker, ...paths] = command.match(new RegExp(literalWord.source, "g"))
    .map(word => word.replace(/^(['"])(.*)\1$/, "$2"))
  if (tool !== "oc-fix") return true
  return marker === "--" && paths.length > 0 && paths.every(path =>
    path.endsWith(".py") && !path.includes("\\") &&
    path.split("/").every(part =>
      part && part !== "." && part !== ".." && ![".git", ".factory", ".opencode"].includes(part)) &&
    path.split("/").at(-1) !== "setup.py" && !qaPath(path) && !target(path, base))
}

export default {
  id: "factory-secret-guard",
  async setup(ctx) {
    const base = ctx.location?.directory ?? ctx.directory ?? process.cwd()
    await ctx.tool.hook("execute.before", event => {
      const input = event.input ?? {}
      const reason = blockReason(event.tool, input, base, true)
      if (reason) throw new Error(reason)
      if (indirectTools.has(event.tool) ||
          ((event.tool === "shell" || event.tool === "bash") && !permittedShell(input, base))) {
        throw new Error(workflowMessage)
      }
    })
    await ctx.permission.hook("evaluate", event => {
      if (!["read", "write", "edit", "patch", "glob", "grep", "shell", "bash", "external_directory"].includes(event.action)) return
      if (event.resources.some(resource => blockReason(event.action, resource, base))) {
        event.effect = "deny"
        event.message = message
      } else if (event.action === "edit" && event.agent === "QA" &&
                 event.resources.some(path => !qaPath(path) || qaExcluded.test(path.split("/").at(-1)))) {
        event.effect = "deny"
        event.message = workflowMessage
      }
    })
  },
}
