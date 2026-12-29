"""Static inventory of unittest discovery risks; does not import test modules."""
import argparse
import ast
import json
import tokenize
from pathlib import Path


def inspect_source(source, filename="<memory>"):
    tree = ast.parse(source, filename=filename)
    functions = []
    classes = []
    hooks = []
    conditional = []
    def scan_conditional(nodes):
        for item in nodes:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if item.name.startswith("test_") or item.name == "load_tests":
                    conditional.append({"name": item.name, "line": item.lineno})
            elif isinstance(item, (ast.Assign, ast.AnnAssign)):
                targets = item.targets if isinstance(item, ast.Assign) else [item.target]
                if any(isinstance(target, ast.Name) and target.id == "load_tests" for target in targets):
                    conditional.append({"name": "load_tests", "line": item.lineno})
            elif isinstance(item, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, getattr(ast, "TryStar", ast.Try), ast.Match)):
                # Only statement lists belonging to compound statements. Never walk
                # arbitrary AST children: expressions and leaf statements have no body.
                for field in ("body", "orelse", "finalbody"):
                    scan_conditional(getattr(item, field, []))
                for handler in getattr(item, "handlers", []):
                    scan_conditional(handler.body)
                for case in getattr(item, "cases", []):
                    scan_conditional(case.body)
    for node in tree.body:
        # Direct-script guards are not imported by unittest discovery.
        # Keep their definitions out of discovery risks; misplaced TestCase
        # methods are repaired in the source and verified by CI.
        is_main_guard = (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name) and node.test.left.id == "__name__"
            and len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq)
            and len(node.test.comparators) == 1 and isinstance(node.test.comparators[0], ast.Constant)
            and node.test.comparators[0].value == "__main__")
        if not is_main_guard and isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, getattr(ast, "TryStar", ast.Try), ast.Match)):
            scan_conditional([node])
    aliases = {"make_load_tests"}
    module_aliases = {"helpers"}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module in {"helpers", "tests.helpers"}:
            aliases.update(alias.asname or alias.name for alias in node.names
                           if alias.name == "make_load_tests")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "helpers":
                    module_aliases.add(alias.asname or "helpers")
                elif alias.name == "tests.helpers" and alias.asname:
                    module_aliases.add(alias.asname)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == "load_tests":
                hooks.append("custom")
            if node.name.startswith("test_"):
                args = node.args
                required_pos = len(args.posonlyargs) + len(args.args) - len(args.defaults)
                required_kw = sum(default is None for default in args.kw_defaults)
                functions.append({
                    "name": node.name,
                    "line": node.lineno,
                    "async": isinstance(node, ast.AsyncFunctionDef),
                    "required_arguments": required_pos + required_kw,
                })
        elif isinstance(node, ast.ClassDef):
            # Record all classes: unittest subclasses need not be named Test*.
            classes.append(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(target, ast.Name) and target.id == "load_tests"
                   for target in targets):
                call = node.value
                func = call.func if isinstance(call, ast.Call) else None
                shared = (isinstance(func, ast.Name) and func.id in aliases) or (
                    isinstance(func, ast.Attribute) and func.attr == "make_load_tests"
                    and isinstance(func.value, ast.Name) and func.value.id in module_aliases)
                hooks.append("shared" if shared else "other")
    return {"functions": functions, "classes": classes, "hooks": hooks, "conditional_definitions": conditional}


def audit(paths):
    rows = []
    for path in sorted(paths):
        try:
            # Match Python's encoding-cookie and BOM handling.
            with tokenize.open(path) as source:
                info = inspect_source(source.read(), str(path))
        except SyntaxError as exc:
            # Keep scanning: one malformed module must not hide later modules
            # or prevent CI from publishing the inventory.
            rows.append({"path": str(path), "functions": [], "classes": [], "hooks": [], "conditional_definitions": [],
                         "risks": ["syntax_error"],
                         "syntax_error": {"line": exc.lineno, "offset": exc.offset,
                                          "message": exc.msg}})
            continue
        except (OSError, UnicodeError) as exc:
            rows.append({"path": str(path), "functions": [], "classes": [], "hooks": [], "conditional_definitions": [],
                         "risks": ["source_read_error"],
                         "source_error": {"type": type(exc).__name__, "message": str(exc)}})
            continue
        if not info["functions"] and not info["conditional_definitions"]:
            continue
        risks = []
        if info["conditional_definitions"]:
            risks.append("conditional_definition_review")
        if not info["hooks"]:
            risks.append("no_load_tests")
        if any(f["async"] for f in info["functions"]):
            risks.append("async_procedural_test")
        if any(f["required_arguments"] for f in info["functions"]):
            risks.append("required_fixture_arguments")
        if info["classes"] and info["hooks"] and "shared" not in info["hooks"]:
            risks.append("mixed_custom_loader_review")
        rows.append({"path": str(path), **info, "risks": risks})
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).parent)
    parser.add_argument("--fail-on-risk", action="store_true")
    args = parser.parse_args(argv)
    paths = sorted(args.root.rglob("test_*.py"))
    rows = audit(paths)
    summary = {"modules_scanned": len(paths),
               "modules_with_procedural_tests": sum(bool(row["functions"]) for row in rows),
               "modules_with_syntax_errors": sum("syntax_error" in row["risks"] for row in rows),
               "modules_with_source_errors": sum("source_read_error" in row["risks"] for row in rows),
               "modules_with_risks": sum(bool(row["risks"]) for row in rows),
               "risk_counts": {risk: sum(risk in row["risks"] for row in rows)
                               for risk in sorted({risk for row in rows for risk in row["risks"]})},
               "modules": rows}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    # Invalid Python is always a failure; discovery risks remain opt-in.
    return int(any(set(row["risks"]) & {"syntax_error", "source_read_error"} for row in rows) or
               (args.fail_on_risk and any(row["risks"] for row in rows)))


if __name__ == "__main__":
    raise SystemExit(main())
