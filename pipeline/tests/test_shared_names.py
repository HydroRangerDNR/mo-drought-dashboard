"""The pipeline's files run in one shared namespace (pipeline/run.py), so a feature file that defines a name another
file already uses changes that file's functions too. This test fails when a file in pipeline/features/ defines a name
at its top level that a section or another feature file also defines. (Names that start with "_" are for loops and
other short-lived values that nothing else reads, so they may repeat.)

    python -m unittest pipeline.tests.test_shared_names -v
"""
import ast
import os
import unittest

from pipeline.run import section_paths

# Names that are replaced on purpose, each explained where it happens: g_outlook.py puts the exact outlook shapes in
# place of the notebook's picture reading, for every later file.
ON_PURPOSE = {"source_latest", "CPC", "CPC_DATES", "HAZARD"}


def top_level_names(path):
    """Names a file binds at its top level: functions, classes, assignments, imports and loop variables."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    names = set()

    def targets(node):
        for part in ast.walk(node):
            if isinstance(part, ast.Name) and isinstance(part.ctx, ast.Store):
                names.add(part.id)

    def visit(body):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                continue    # the same module under the same name is no clash
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                for target in getattr(node, "targets", None) or [node.target]:
                    targets(target)
            elif isinstance(node, (ast.For, ast.While, ast.If, ast.With, ast.Try)):
                if isinstance(node, ast.For):
                    targets(node.target)
                for part in ("body", "orelse", "finalbody"):
                    visit(getattr(node, part, []))
                for handler in getattr(node, "handlers", []):
                    visit(handler.body)
    visit(tree.body)
    return names


class SharedNames(unittest.TestCase):
    def test_no_feature_file_redefines_a_name(self):
        seen, clashes = {}, []
        for path in section_paths():
            file = os.path.basename(path)
            for name in sorted(top_level_names(path)):
                is_feature = os.sep + "features" + os.sep in path
                if name in seen and is_feature and name not in ON_PURPOSE and not name.startswith("_"):
                    clashes.append(f"{name}: {seen[name]} and {file}")
                seen.setdefault(name, file)
        self.assertEqual(clashes, [], "names defined twice in the shared namespace")


if __name__ == "__main__":
    unittest.main()
