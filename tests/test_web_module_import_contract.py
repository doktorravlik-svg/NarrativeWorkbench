"""Static ES-module wiring checks for the standalone Authoring UI entrypoint."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "novelforge_runtime" / "web"
APP = (WEB / "app.js").read_text(encoding="utf-8")

IMPORT_RE = re.compile(
    r'import\s*\{([^}]+)\}\s*from\s*["\']([^"\']+)["\']\s*;',
    re.MULTILINE,
)
EXPORT_RE = re.compile(
    r'\bexport\s+(?:async\s+)?(?:function|class|const|let|var)\s+([A-Za-z_$][\w$]*)'
)
CALL_RE = re.compile(r'\b(create[A-Za-z0-9_$]*Feature)\s*\(')


def test_app_factory_calls_are_imported():
    imported = set()
    module_imports = []
    for names, specifier in IMPORT_RE.findall(APP):
        module_imports.append((names, specifier))
        for item in names.split(","):
            token = item.strip().split(" as ")[-1].strip()
            if token:
                imported.add(token)
    called = set(CALL_RE.findall(APP))
    missing = sorted(called - imported)
    assert not missing, f"app.js calls feature factories without importing them: {missing}"


def test_named_local_module_imports_exist():
    missing = []
    for names, specifier in module_imports_from_app():
        if not specifier.startswith("."):
            continue
        target = (WEB / specifier).resolve()
        if not target.is_file():
            missing.append(f"{specifier}: target file does not exist")
            continue
        source = target.read_text(encoding="utf-8")
        exports = set(EXPORT_RE.findall(source))
        for item in names.split(","):
            name = item.strip().split(" as ")[0].strip()
            if name and name not in exports:
                missing.append(f"{specifier}: missing named export {name}")
    assert not missing, "Invalid app.js imports:\\n" + "\\n".join(missing)


def module_imports_from_app():
    return IMPORT_RE.findall(APP)


if __name__ == "__main__":
    test_app_factory_calls_are_imported()
    test_named_local_module_imports_exist()
    print("Authoring UI module import contract: PASS")
