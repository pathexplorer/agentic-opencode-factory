import assert from "node:assert/strict"
import { linkSync, mkdtempSync, rmdirSync, symlinkSync, unlinkSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import test from "node:test"
import guard from "../container/plugins/secret-guard/index.js"

const message = "Credential access blocked by factory secret guard."
const sentinel = "SYNTHETIC_GUARD_SENTINEL_123"

async function setup(t) {
  const directory = mkdtempSync(join(tmpdir(), "factory guard "))
  const files = []
  t.after(() => {
    for (const file of files) unlinkSync(file)
    rmdirSync(directory)
  })
  function fixture(name) {
    const file = join(directory, name)
    files.push(file)
    return file
  }
  writeFileSync(fixture(".env.example"), "API_KEY=your_placeholder")
  writeFileSync(fixture("notes.txt"), "ordinary text")
  writeFileSync(fixture("config.txt"), `API_KEY=${sentinel}`)
  writeFileSync(fixture(".env"), sentinel)
  symlinkSync(".env", fixture("alias.txt"))

  const hooks = {}
  const register = (name, callback) => { hooks[name] = callback }
  assert.equal(guard.id, "factory-secret-guard")
  await guard.setup({ directory, tool: { hook: register }, permission: { hook: register } })
  return {
    directory,
    fixture,
    before: async (tool, input) => hooks["execute.before"]({ tool, input }),
    evaluate: async event => hooks.evaluate(event),
  }
}

test("both hooks deny protected targets with a fixed, silent response", async t => {
  const logs = ["log", "info", "warn", "error", "debug"].map(
    method => t.mock.method(console, method, () => {}),
  )
  const { before, evaluate } = await setup(t)
  for (const [action, input, resource] of [
    ["read", { filePath: "src/../.env.local" }, "src/../.env.local"],
    ["read", { path: "config.txt" }, "config.txt"],
    ["read", { path: "alias.txt" }, "alias.txt"],
    ["read", { path: ".env.example.bak" }, ".env.example.bak"],
    ["read", { path: ".local/share/opencode/.env.example" }, ".local/share/opencode/.env.example"],
    ["write", { file: "server.pem" }, "server.pem"],
    ["edit", { path: "credentials.json" }, "credentials.json"],
    ["glob", { pattern: "**/.env.*" }, "**/.env.*"],
    ["grep", { pattern: "test", include: "**/auth.json" }, "**/auth.json"],
    ["shell", { command: `cat '${sentinel}/.env'` }, `cat '${sentinel}/.env'`],
    ["shell", { command: 'cat "$HOME/.local/share/opencode/store"' }, 'cat "$HOME/.local/share/opencode/store"'],
    ["bash", { command: "cat 'test dir/id_ed25519'" }, "cat 'test dir/id_ed25519'"],
  ]) {
    await assert.rejects(before(action, input), error =>
      error.message === message && !error.stack.includes(sentinel))
    const event = { action, resources: ["notes.txt", resource], effect: "allow" }
    await evaluate(event)
    assert.equal(event.effect, "deny")
    assert.equal(event.message, message)
  }
  for (const log of logs) assert.equal(log.mock.callCount(), 0)
})

test("ordinary files, templates and unrelated permission decisions stay unchanged", async t => {
  const { before, evaluate } = await setup(t)
  for (const [action, input, resource] of [
    ["read", { path: "notes.txt" }, "notes.txt"],
    ["read", { path: ".env.example" }, ".env.example"],
    ["shell", { command: "cat 'app/.env.example'" }, "cat 'app/.env.example'"],
    ["grep", { pattern: "hello", include: "*.md" }, "*.md"],
    ["provider.use", {}, ".env"],
  ]) {
    await before(action, input)
    for (const effect of ["ask", "allow", "deny"]) {
      const event = { action, resources: [resource], effect, message: "existing" }
      const original = structuredClone(event)
      await evaluate(event)
      assert.deepEqual(event, original)
    }
  }
})

test("linked edit and patch targets are blocked without blocking ordinary reads or creation", async t => {
  const { before, directory, fixture } = await setup(t)
  symlinkSync("notes.txt", fixture("notes-link.txt"))
  symlinkSync(".", fixture("parent-link"))
  linkSync(join(directory, "notes.txt"), fixture("hard-link.txt"))
  const blocked = /Operation blocked by factory workflow guard/

  await assert.rejects(before("write", { filePath: "notes-link.txt" }), blocked)
  await assert.rejects(before("edit", { filePath: "hard-link.txt" }), blocked)
  await assert.rejects(before("write", { filePath: "parent-link/new.txt" }), blocked)
  const mixed = "*** Begin Patch\n*** Add File: allowed.txt\n+allowed\n" +
    "*** Update File: ordinary.txt\n*** Move to: parent-link/moved.txt\n@@\n-old\n+new\n*** End Patch"
  await assert.rejects(before("apply_patch", { patchText: mixed }), blocked)
  await before("read", { filePath: "notes-link.txt" })
  await before("write", { filePath: "new-directory/ordinary.txt" })
})
