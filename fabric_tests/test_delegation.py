import re
import unittest
from fnmatch import fnmatchcase
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHILDREN = ("Architect", "Engineer", "Utility Engineer", "QA")
PERMISSION_RULE = re.compile(
    r'  - (?:action: (\w+)\n    resource: ("[^"]+"|[\w.-]+)\n    effect: (allow|deny)'
    r'|\{ action: (\w+), resource: ("[^"]+"|[\w.-]+), effect: (allow|deny) \})\n'
)
HELPER = "python3 -I /opt/factory-git.py"


def plain(text):
    return " ".join(text.replace("**", "").replace("`", "").split())


def agent(name):
    text = (ROOT / "agents" / f"{name}.md").read_text()
    _, header, body = text.split("---\n", 2)
    return header, plain(body)


def permission_rules(text):
    rules = []
    for fields in PERMISSION_RULE.findall(text):
        action, resource, effect = fields[:3] if fields[0] else fields[3:]
        rules.append((action, resource.strip('"'), effect))
    return rules


class DelegationTests(unittest.TestCase):
    workflow = plain((ROOT / "AGENTS.md").read_text())

    def test_ordered_permissions(self):
        for name in ("TechLead", *CHILDREN):
            with self.subTest(agent=name):
                header, _ = agent(name)
                mode = "primary" if name == "TechLead" else "subagent"
                self.assertIn(f"name: {name}\n", header)
                self.assertIn(f"\nmode: {mode}\n", header)
                # Parse the flat rule list and reject unconsumed directives.
                rules = re.sub(r"(?m)^\s*#.*\n", "", header.split("\npermissions:\n")[1])
                self.assertEqual(PERMISSION_RULE.sub("", rules), "")
                parsed = permission_rules(rules)
                self.assertEqual({action for action, _, _ in parsed}, {"subagent", "edit", "shell"})
                for action in ("edit", "shell"):
                    self.assertEqual(next((resource, effect) for rule_action, resource, effect in parsed
                                          if rule_action == action), ("*", "deny"))
                actual = [
                    (resource, effect)
                    for action, resource, effect in parsed
                    if action == "subagent"
                ]
                allowed = CHILDREN if name == "TechLead" else ()
                self.assertEqual(actual, [("*", "deny"), *((r, "allow") for r in allowed)])
                for target in (*CHILDREN, "TechLead", "Unknown", "UtilityEngineer"):
                    effect = next(e for r, e in reversed(actual) if fnmatchcase(target, r))
                    self.assertEqual(effect, "allow" if target in allowed else "deny")

    def test_planning_permissions(self):
        for name, edits, commands in (
            ("TechLead", ("approved_spec.md", "implementation_plan.md"), (
                "oc-env-check",
                "python3 -I /opt/factory-git.py status",
                "python3 -I /opt/factory-git.py phase intake",
                "git --no-optional-locks -c core.fsmonitor=false status --short --branch --untracked-files=all",
                "git rev-parse --verify HEAD",
                "git rev-parse --verify HEAD^{tree}",
                "git --no-pager diff --no-ext-diff --no-textconv",
                "git --no-pager diff --cached --no-ext-diff --no-textconv",
                f"{HELPER} review -- *",
                f"{HELPER} approve --branch * --head * --tree * -- *",
            )),
            ("Architect", ("implementation_plan.md",), (
                "oc-env-check",
                "python3 -I /opt/factory-git.py status",
                "python3 -I /opt/factory-git.py phase design",
            )),
        ):
            header, body = agent(name)
            for action, allowed in (("edit", edits), ("shell", commands)):
                with self.subTest(agent=name, action=action):
                    self.assertEqual(
                        [
                            (resource, effect)
                            for rule_action, resource, effect in permission_rules(header)
                            if rule_action == action
                        ],
                        [("*", "deny"), *((resource, "allow") for resource in allowed)],
                    )
            for command in commands:
                self.assertIn(command.partition(" *")[0], body)

    def test_role_specific_shell_permissions(self):
        every_role = ("TechLead", *CHILDREN)
        engineering = ("Engineer", "Utility Engineer")
        for resource, allowed in (
            (f"{HELPER} status", every_role),
            (f"{HELPER} checkpoint", ()),
            (f"{HELPER} phase intake", ("TechLead",)),
            (f"{HELPER} phase design", ("Architect",)),
            (f"{HELPER} phase implementation", ("Engineer",)),
            (f"{HELPER} phase qa", ("QA",)),
            (f"{HELPER} review -- tests/test_app.py", ("TechLead",)),
            (f"{HELPER} approve --branch refs/heads/main --head unborn --tree TREE -- tests/test_app.py",
             ("TechLead",)),
            (f'{HELPER} finish -m "fix: app" -- tests/test_app.py', ("QA",)),
            (f"{HELPER} finish --message change -- tests/test_app.py", ()),
            ("git rev-parse --verify HEAD^{tree}", ("TechLead", "QA")),
            ("git add -- src/main.py", ()),
            ("oc-bootstrap", engineering),
            ("oc-bootstrap --validation", ()),
            ("oc-fix -- src/app.py", engineering),
            ("oc-fix src/app.py", ()),
            ("oc-lint", ("Engineer",)),
            ("oc-test", ()),
        ):
            for name in every_role:
                with self.subTest(agent=name, command=resource):
                    rules = permission_rules(agent(name)[0])
                    effect = next(e for action, pattern, e in reversed(rules)
                                  if action == "shell" and fnmatchcase(resource, pattern))
                    self.assertEqual(effect, "allow" if name in allowed else "deny")

    def test_role_specific_edit_permissions(self):
        engineering = ("Engineer", "Utility Engineer")
        for path, allowed in (
            ("approved_spec.md", ("TechLead",)),
            ("implementation_plan.md", ("TechLead", "Architect")),
            ("app/implementation_plan.md", ()),
            ("src/app.py", engineering),
            ("pyproject.toml", engineering),
            ("app/uv.lock", engineering),
            ("tests/fixture.py", ("QA",)),
            ("app/test/fixture.json", ("QA",)),
            ("app/fabric_tests/test_fixture.py", ("QA",)),
            ("src/test_app.py", ("QA",)),
            ("src/app_test.py", ("QA",)),
            ("app/src/app.spec.js", ("QA",)),
            ("app/docs/usage.md", ("QA",)),
            ("README.MD", ("QA",)),
            ("app/.env.example", ("QA",)),
            ("app/contest/fixture.py", engineering),
            ("src/not_a_test_helpers.py", engineering),
        ):
            for name in ("TechLead", *CHILDREN):
                with self.subTest(agent=name, path=path):
                    rules = permission_rules(agent(name)[0])
                    effect = next(e for action, pattern, e in reversed(rules)
                                  if action == "edit" and fnmatchcase(path, pattern))
                    self.assertEqual(effect, "allow" if name in allowed else "deny")

    def test_child_returns(self):
        for name in CHILDREN:
            with self.subTest(agent=name):
                _, body = agent(name)
                handoff = body.partition("# Handoff")[2]
                self.assertRegex(handoff, r"Return .*?blocker or request to @TechLead")
                self.assertIn("Never delegate", handoff)
                self.assertNotRegex(
                    body, r"(?i)\b(?:invoke|delegate to|return control to|instructions from) "
                    r"@?(?:Architect|Engineer|Utility Engineer|QA)\b",
                )

    def test_routes(self):
        self.assertRegex(self.workflow, r"Fast-Track .*?skip the spec and Architect.*?Engineer.*?assigns QA")
        self.assertRegex(self.workflow, r"NO-GO: .*?halt .*?NOT create approved_spec\.md.*?NOT invoke")
        self.assertRegex(
            self.workflow, r"user confirmation.*?GO WITH CHANGES:.*?approved_spec\.md.*?@Architect"
            r".*?implementation_plan\.md.*?@TechLead.*?assigns Engineer.*?assigns QA",
        )

    def test_unattended_confirmation(self):
        _, techlead = agent("TechLead")
        self.assertIn("In run --auto, end the run at that point.", self.workflow)
        self.assertIn("Only explicit user confirmation for the current scope", self.workflow)
        self.assertRegex(techlead, r"do not confirm intake.*?run --auto.*?final result")
        self.assertRegex(
            techlead, r"has not explicitly approved the verdict and scope.*?ends a run --auto task"
            r".*?Once the user confirms the verdict and scope, produce approved_spec\.md",
        )

    def test_boilerplate_round_trip(self):
        self.assertRegex(
            self.workflow, r"boilerplate, Engineer pauses.*?returns .*?to TechLead.*?assigns Utility Engineer"
            r".*?reviews .*?oc-fix.*?reassigns Engineer to integrate.*?implementation.*?oc-fix.*?oc-lint",
        )

    def test_missing_return_and_already_delivered(self):
        self.assertRegex(self.workflow, r"one child at a time.*?Wait .*?review .*?explicit return")
        self.assertRegex(self.workflow, r"Stop for manual review on missing.*?ambiguous results")
        self.assertRegex(self.workflow, r"already delivered at live HEAD.*?stop without dispatching or repeating finish")

    def test_failed_gates(self):
        self.assertRegex(
            self.workflow, r"oc-precommit or oc-test failure.*?QA returns.*?TechLead updates"
            r".*?implementation_plan\.md.*?approved_spec\.md.*?Fast-Track: update scoped instructions"
            r".*?assigning Engineer.*?repeating QA.*?at most 3 retries after the initial attempt.*?stop",
        )

    def test_delivery(self):
        _, qa = agent("QA")
        self.assertRegex(self.workflow, r"QA preparation.*?literal project-relative task paths")
        self.assertRegex(
            self.workflow, r"Only TechLead runs review and approve.*?separate delivery-only assignment"
            r".*?approved tree ID, identical paths and reviewed commit message.*?finish.*?once",
        )
        self.assertRegex(qa, r"Stop for manual review on Git/helper errors.*?pending publication")
        for text in (qa, self.workflow):
            self.assertRegex(text, r"successful finish.*?delivered.*?live HEAD.*?HEAD\^\{tree\}"
                             r".*?approved tree.*?report.*?checkpoint")
        self.assertIn("Never replay a commit", self.workflow)
