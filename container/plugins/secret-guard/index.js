import { realpathSync, readFileSync, statSync } from "node:fs"
import { homedir } from "node:os"
import { resolve } from "node:path"

const message = "Credential access blocked by factory secret guard."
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

function target(value, base, scan = false) {
  if (typeof value !== "string" || !value) return false
  const path = resolve(base, value.replaceAll("\\", "/").replace(/^~(?=\/|$)/, homedir()))
  if (protectedPath(path)) return true
  try {
    const actual = realpathSync(path)
    return protectedPath(actual) || (scan && sensitiveText(actual))
  } catch (error) {
    // New files and search patterns need not exist.
    return scan && error.code !== "ENOENT"
  }
}

function shell(command, base) {
  if (/\bprintenv\b|(?:^|[;&|\n])\s*(?:env|set)\s*(?:$|[;&|>\n])|\$\{?\w*(?:KEY|TOKEN|SECRET|PASSW(?:OR)?D)/i.test(command)) return true
  // Inspect literal references, including quoted paths and --option=value.
  const plain = command.replace(/\\\n|\\|['"]/g, "").replaceAll("${HOME}", homedir())
  return plain.split(/[\s;&|<>()=`:,]+/).some(word => target(word, base))
}

function blocked(action, input, base) {
  const args = typeof input === "string" ? { path: input } : input
  const paths = [args.path, args.filePath, args.file, args.directory, args.workdir]
  if (action === "glob" || action === "grep") paths.push(args.pattern, args.include)
  if (action === "patch" || action === "apply_patch") {
    const patch = typeof input === "string" ? input : args.patchText ?? args.patch ?? args.input ?? ""
    for (const match of patch.matchAll(/^\*\*\* (?:Add File|Update File|Delete File|Move to):\s*(.+)$/gm)) {
      paths.push(match[1].trim())
    }
  }
  if (action === "shell" || action === "bash" || action === "execute") {
    const command = typeof input === "string" ? input : args.command ?? args.code ?? ""
    return target(args.workdir, base) || shell(command, resolve(base, args.workdir ?? "."))
  }
  return paths.some(path => target(path, base, action === "read"))
}

export default {
  id: "factory-secret-guard",
  async setup(ctx) {
    const base = typeof ctx.directory === "string" ? ctx.directory : process.cwd()
    await ctx.tool.hook("execute.before", event => {
      if (blocked(event.tool, event.input ?? {}, base)) throw new Error(message)
    })
    await ctx.permission.hook("evaluate", event => {
      if (!["read", "write", "edit", "patch", "glob", "grep", "shell", "bash", "external_directory"].includes(event.action)) return
      if (event.resources.some(resource => blocked(event.action, resource, base))) {
        event.effect = "deny"
        event.message = message
      }
    })
  },
}
