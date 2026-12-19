"""Additive-change checker for the local HTTP API description.

From release 1.0.0, ``/v1`` takes only additive changes. This script compares ``schemas/openapi.json`` with the
committed baseline ``schemas/openapi.baseline.json`` and reports every change that a client written against the
baseline could not survive. Standard library only; it never modifies a file.

What counts as a change that is not additive:

* A path, an operation, a response status or a response property that is gone.
* A parameter that is gone, or a new parameter that is required, or a parameter that became required.
* A request property that is gone, or a new request property that is required, or a request property that became
  required.
* A response property that is no longer always present (it left ``required``).
* A type that no longer accepts what it accepted (request) or that allows more than it did (response).
* An enum value that is gone, and a ``const`` that changed, except that a document's ``schema_version`` may rise:
  an additive change to a document raises it.
* A limit (``minimum``, ``maximum``, ``minLength``, ``maxLength``, ``minItems``, ``maxItems``) that is tighter for a
  request or looser for a response, and a ``pattern`` that changed.

What does not count: a new path, operation, optional parameter, optional property, enum value or response status;
text such as ``description``, ``title``, ``summary`` and ``example``; and the ``x-`` extensions.

The baseline does not exist before the first release candidate. Until then the check reports that it has nothing to
compare with and passes. The change that commits the baseline is the release candidate's own change.

Usage: ``python scripts/check_api_additive.py [--baseline PATH] [--current PATH]``. Exit status 0 when every change is
additive (or no baseline exists), 1 when a change is not, and 2 when a file cannot be read.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Final

CURRENT_NAME: Final = "openapi.json"
BASELINE_NAME: Final = "openapi.baseline.json"
HTTP_METHODS: Final = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
LOWER_BOUNDS: Final = ("minimum", "exclusiveMinimum", "minLength", "minItems", "minProperties")
UPPER_BOUNDS: Final = ("maximum", "exclusiveMaximum", "maxLength", "maxItems", "maxProperties")
UNION_KEYS: Final = ("anyOf", "oneOf")

Schema = dict[str, Any]


class Comparer:
    """Compares two OpenAPI documents and collects the changes that are not additive."""

    def __init__(self, old: Schema, new: Schema) -> None:
        """Keep both documents; ``problems`` fills as ``compare`` runs."""
        self.old = old
        self.new = new
        self.problems: list[str] = []
        self._memo: dict[tuple[str, str, str], bool] = {}
        self._trial_memo: dict[tuple[str, str, str], bool] = {}
        self._trial = 0

    def compare(self) -> list[str]:
        """Return one line for each change that is not additive."""
        old_paths: Schema = self.old.get("paths", {})
        new_paths: Schema = self.new.get("paths", {})
        for path, old_item in old_paths.items():
            new_item = new_paths.get(path)
            if new_item is None:
                self.problems.append(f"{path}: the path is gone")
                continue
            for method in HTTP_METHODS:
                if method in old_item:
                    self._operation(f"{method.upper()} {path}", old_item[method], new_item.get(method))
        return self.problems

    def _operation(self, where: str, old: Schema, new: Schema | None) -> None:
        """Compare one operation's parameters, request body and responses."""
        if new is None:
            self.problems.append(f"{where}: the operation is gone")
            return
        self._parameters(where, old.get("parameters", []), new.get("parameters", []))
        old_body = _body_schema(old.get("requestBody"))
        new_body = _body_schema(new.get("requestBody"))
        if old_body is not None and new_body is None:
            self.problems.append(f"{where}: the request body is gone")
        elif old_body is not None and new_body is not None:
            self.schema(old_body, new_body, "request", f"{where} request body")
        elif old_body is None and new_body is not None and (new.get("requestBody") or {}).get("required"):
            self.problems.append(f"{where}: a request body became required")
        for status, old_response in old.get("responses", {}).items():
            new_response = new.get("responses", {}).get(status)
            if new_response is None:
                self.problems.append(f"{where}: the {status} response is gone")
                continue
            old_content = _body_schema(old_response)
            new_content = _body_schema(new_response)
            if old_content is not None and new_content is None:
                self.problems.append(f"{where}: the {status} response has no body any more")
            elif old_content is not None and new_content is not None:
                self.schema(old_content, new_content, "response", f"{where} {status} response")

    def _parameters(self, where: str, old: list[Schema], new: list[Schema]) -> None:
        """Compare the parameters of one operation, keyed by place and name."""
        old_by = {(p["in"], p["name"]): p for p in (self._resolve(item, self.old) for item in old)}
        new_by = {(p["in"], p["name"]): p for p in (self._resolve(item, self.new) for item in new)}
        for key, old_param in old_by.items():
            label = f"{where} {key[0]} parameter {key[1]}"
            new_param = new_by.get(key)
            if new_param is None:
                self.problems.append(f"{label}: the parameter is gone")
                continue
            if new_param.get("required") and not old_param.get("required"):
                self.problems.append(f"{label}: the parameter became required")
            self.schema(old_param.get("schema", {}), new_param.get("schema", {}), "request", label)
        for key, new_param in new_by.items():
            if key not in old_by and new_param.get("required"):
                self.problems.append(f"{where} {key[0]} parameter {key[1]}: a new parameter is required")

    def _resolve(self, node: Schema, document: Schema) -> Schema:
        """Follow ``$ref`` links in ``document`` until ``node`` is not a reference."""
        for _ in range(32):
            ref = node.get("$ref")
            if not isinstance(ref, str):
                return node
            target: Any = document
            for part in ref.removeprefix("#/").split("/"):
                target = target[part]
            node = target
        raise ValueError("a $ref chain is too long")

    def schema(self, old: Schema, new: Schema, mode: str, where: str) -> bool:
        """Compare two schemas; ``mode`` is ``request`` (the client sends) or ``response`` (the client reads).

        Returns whether the schemas are compatible. A pair that is being compared already counts as compatible, which
        ends a loop through a schema that refers to itself; a pair that was compared before reports once.
        """
        memo = self._trial_memo if self._trial else self._memo
        key = (
            old.get("$ref") or json.dumps(old, sort_keys=True, ensure_ascii=False),
            new.get("$ref") or json.dumps(new, sort_keys=True, ensure_ascii=False),
            mode,
        )
        if key in memo:
            return memo[key]
        memo[key] = True
        before = len(self.problems)
        old_node = self._resolve(old, self.old)
        new_node = self._resolve(new, self.new)
        if any(union in old_node or union in new_node for union in UNION_KEYS):
            self._union(old_node, new_node, mode, where)
        else:
            self._plain(old_node, new_node, mode, where)
        memo[key] = len(self.problems) == before
        return memo[key]

    def _union(self, old: Schema, new: Schema, mode: str, where: str) -> None:
        """Every option of the old union must still exist in the new one; a new option may be added."""
        old_options = [self._resolve(o, self.old) for u in UNION_KEYS for o in old.get(u, [])] or [old]
        new_options = [self._resolve(o, self.new) for u in UNION_KEYS for o in new.get(u, [])] or [new]
        for option in old_options:
            if not any(self._matches(option, candidate, mode) for candidate in new_options):
                self.problems.append(f"{where}: a form of the value is gone or changed ({_describe(option)})")

    def _matches(self, old: Schema, new: Schema, mode: str) -> bool:
        """Return whether ``new`` still covers ``old``, without recording problems."""
        before = len(self.problems)
        self._trial += 1
        try:
            return self.schema(old, new, mode, "")
        finally:
            self._trial -= 1
            del self.problems[before:]

    def _plain(self, old: Schema, new: Schema, mode: str, where: str) -> None:
        """Compare two schemas that are not unions."""
        self._types(old, new, mode, where)
        if "const" in old and old.get("const") != new.get("const") and not _is_version_rise(where, old, new):
            self.problems.append(f"{where}: the constant changed from {old['const']!r} to {new.get('const')!r}")
        new_enum: list[Any] | None = new.get("enum")
        if "enum" in old and new_enum is not None:
            gone = [value for value in old["enum"] if value not in new_enum]
            if gone:
                self.problems.append(f"{where}: enum values are gone: {gone!r}")
        self._limits(old, new, mode, where)
        if old.get("pattern") != new.get("pattern") and ("pattern" in new if mode == "request" else "pattern" in old):
            self.problems.append(f"{where}: the pattern changed")
        self._properties(old, new, mode, where)
        if isinstance(old.get("items"), dict) and isinstance(new.get("items"), dict):
            self.schema(old["items"], new["items"], mode, f"{where}[]")
        old_extra, new_extra = old.get("additionalProperties"), new.get("additionalProperties")
        if isinstance(old_extra, dict) and isinstance(new_extra, dict):
            self.schema(old_extra, new_extra, mode, f"{where}{{}}")
        elif old_extra is not False and new_extra is False and mode == "request":
            self.problems.append(f"{where}: unknown keys are no longer accepted")

    def _types(self, old: Schema, new: Schema, mode: str, where: str) -> None:
        """A request type may only widen; a response type may only narrow."""
        if "type" not in old and "type" not in new:
            return
        old_types = _type_set(old)
        new_types = _type_set(new)
        if mode == "request" and not old_types <= new_types:
            self.problems.append(f"{where}: the type changed from {sorted(old_types)} to {sorted(new_types)}")
        if mode == "response" and not new_types <= old_types:
            self.problems.append(f"{where}: the type changed from {sorted(old_types)} to {sorted(new_types)}")

    def _limits(self, old: Schema, new: Schema, mode: str, where: str) -> None:
        """A request limit may only loosen; a response limit may only tighten."""
        for name in (*LOWER_BOUNDS, *UPPER_BOUNDS):
            lower = name in LOWER_BOUNDS
            if mode == "request":
                tighter = name in new and (
                    name not in old or (new[name] > old[name] if lower else new[name] < old[name])
                )
            else:
                tighter = name in old and (
                    name not in new or (new[name] < old[name] if lower else new[name] > old[name])
                )
            if tighter:
                self.problems.append(f"{where}: the limit {name} changed from {old.get(name)!r} to {new.get(name)!r}")

    def _properties(self, old: Schema, new: Schema, mode: str, where: str) -> None:
        """Compare object properties and the required lists."""
        old_props: Schema = old.get("properties", {})
        new_props: Schema = new.get("properties", {})
        for name, old_prop in old_props.items():
            if name not in new_props:
                self.problems.append(f"{where}: the property {name} is gone")
                continue
            self.schema(old_prop, new_props[name], mode, f"{where}.{name}")
        old_required = set(old.get("required", []))
        new_required = set(new.get("required", []))
        if mode == "request":
            for name in sorted(new_required - old_required):
                self.problems.append(f"{where}: the property {name} became required")
        else:
            for name in sorted(old_required - new_required):
                if name in new_props:
                    self.problems.append(f"{where}: the property {name} is no longer always present")


def _type_set(node: Schema) -> set[str]:
    """Return the ``type`` of a schema as a set of names."""
    value = node.get("type", [])
    return {value} if isinstance(value, str) else set(value)


def _is_version_rise(where: str, old: Schema, new: Schema) -> bool:
    """Return whether a ``schema_version`` constant rose, which every additive change to a document does."""
    before, after = old.get("const"), new.get("const")
    return where.endswith(".schema_version") and isinstance(before, int) and isinstance(after, int) and after > before


def _describe(node: Schema) -> str:
    """Return a short name for one form of a value."""
    return str(node.get("type") or node.get("const") or node.get("$ref") or "object")


def _body_schema(holder: Schema | None) -> Schema | None:
    """Return the JSON schema of a request body or a response, or ``None`` when there is none."""
    if not holder:
        return None
    content = holder.get("content", {})
    media = content.get("application/json") or next(iter(content.values()), None)
    if media is None:
        return None
    return media.get("schema", {})  # type: ignore[no-any-return]


def compare_documents(old: Schema, new: Schema) -> list[str]:
    """Return the changes from ``old`` to ``new`` that are not additive."""
    comparer = Comparer(old, new)
    problems = comparer.compare()
    return sorted(set(problems))


def _repository_root() -> Path:
    """Return the root folder of the repository this script lives in."""
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, check=True, text=True)
    return Path(top.stdout.strip())


def main(argv: list[str] | None = None) -> int:
    """Run the check and return the exit status."""
    parser = argparse.ArgumentParser(description="Fail on a change to the API description that is not additive.")
    parser.add_argument("--baseline", type=Path, default=None, help="the committed baseline")
    parser.add_argument("--current", type=Path, default=None, help="the generated description")
    args = parser.parse_args(argv)
    if args.baseline is None or args.current is None:
        schemas = _repository_root() / "schemas"
        args.baseline = args.baseline or schemas / BASELINE_NAME
        args.current = args.current or schemas / CURRENT_NAME
    if not args.baseline.is_file():
        sys.stdout.write(f"check_api_additive: no baseline at {args.baseline.name} yet; nothing to compare with.\n")
        return 0
    try:
        old = json.loads(args.baseline.read_text(encoding="utf-8"))
        new = json.loads(args.current.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.stderr.write(f"check_api_additive: cannot read a file: {error}\n")
        return 2
    problems = compare_documents(old, new)
    if problems:
        sys.stderr.write(f"check_api_additive: {len(problems)} change(s) that are not additive:\n")
        for problem in problems:
            sys.stderr.write(f"  - {problem}\n")
        return 1
    sys.stdout.write("check_api_additive: every change from the baseline is additive.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
