import re
import unittest
from fnmatch import fnmatchcase
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHILDREN = ("Architect", "Engineer", "Utility Engineer", "QA")
PERMISSION_RULE = re.compile(
    r'  - action: (\w+)\n    resource: ("[^"]+"|[\w.-]+)\n    effect: (allow|deny)\n'
)


def plain(text):
    return " ".join(text.replace("**", "").replace("`", "").split())


def agent(name):
    text = (ROOT / "agents" / f"{name}.md").read_text()
    _, header, body = text.split("---\n", 2)
    return header, plain(body)


class DelegationTests(unittest.TestCase):
    workflow = plain((ROOT / "AGENTS.md").read_text())

    def test_ordered_permissions(self):
        for name in ("TechLead", *CHILDREN):
            with self.subTest(agent=name):
                header, _ = agent(name)
                mode = "primary" if name == "TechLead" else "subagent"
                self.assertIn(f"name: {name}\n", header)
                self.assertIn(f"\nmode: {mode}\n", header)
                # Parse only the flat rule list; reject unconsumed directives.
                rules = header.split("\npermissions:\n")[1]
                self.assertEqual(PERMISSION_RULE.sub("", rules), "")
                parsed = PERMISSION_RULE.findall(rules)
                actions = {"subagent", "edit", "shell"} if name in ("TechLead", "Architect") else {"subagent"}
                self.assertEqual({action for action, _, _ in parsed}, actions)
                actual = [
                    (resource.strip('"'), effect)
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
                "git --no-pager diff --no-ext-diff --no-textconv",
                "git --no-pager diff --cached --no-ext-diff --no-textconv",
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
                            (resource.strip('"'), effect)
                            for rule_action, resource, effect in PERMISSION_RULE.findall(header)
                            if rule_action == action
                        ],
                        [("*", "deny"), *((resource, "allow") for resource in allowed)],
                    )
            for command in commands:
                self.assertIn(command, body)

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
        self.assertRegex(self.workflow, r"QA owns tests and finish.*?literal task files")
        self.assertRegex(qa, r"Stop for manual review on Git/helper errors.*?pending publication")
        for text in (qa, self.workflow):
            self.assertRegex(text, r"successful finish.*?delivered match\w+ live HEAD.*?report.*?checkpoint")
        self.assertIn("Never replay a commit", self.workflow)
