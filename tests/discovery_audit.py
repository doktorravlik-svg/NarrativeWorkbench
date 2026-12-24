"""Static inventory of unittest discovery risks; does not import test modules."""
import argparse
import ast
import json
from pathlib import Path


def inspect_source(source, filename="<memory>"):
    tree = ast.parse(source, filename=filename)
    functions = []
    classes = []
    hooks = []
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
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            classes.append(node.name)
        elif isinstance(node, ast.Assign):
            if any(isinstance(target, ast.Name) and target.id == "load_tests"
                   for target in node.targets):
                if (isinstance(node.value, ast.Call)
                        and isinstance(node.value.func, ast.Name)
                        and node.value.func.id == "make_load_tests"):
                    hooks.append("shared")
                else:
                    hooks.append("other")
    return {"functions": functions, "classes": classes, "hooks": hooks}


def audit(paths):
    rows = []
    for path in sorted(paths):
        info = inspect_source(path.read_text(encoding="utf-8"), str(path))
        if not info["functions"]:
            continue
        risks = []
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
    rows = audit(args.root.rglob("test_*.py"))
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return int(args.fail_on_risk and any(row["risks"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
