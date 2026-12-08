import json
import os
import secrets
import sys
from pathlib import Path
from typing import Any

import yaml
from yaml.constructor import ConstructorError
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode


def validate_node(node: Node, active: set[int], visited: set[int]) -> None:
    identity = id(node)
    if identity in active:
        raise ValueError("Cyclic YAML aliases are not supported")
    if identity in visited:
        return
    active.add(identity)
    if isinstance(node, MappingNode):
        keys: set[str] = set()
        for key, value in node.value:
            if key.tag != "tag:yaml.org,2002:merge":
                if not isinstance(key, ScalarNode) or key.tag != "tag:yaml.org,2002:str":
                    raise ConstructorError(
                        None, None, "YAML mapping keys must be strings", key.start_mark
                    )
                if key.value in keys:
                    raise ConstructorError(
                        None, None, f"Duplicate YAML key: {key.value}", key.start_mark
                    )
                keys.add(key.value)
            validate_node(value, active, visited)
    elif isinstance(node, SequenceNode):
        for child in node.value:
            validate_node(child, active, visited)
    active.remove(identity)
    visited.add(identity)


def parse_yaml(source: str) -> Any:
    loader = yaml.SafeLoader(source)
    try:
        node = loader.get_single_node()
        if node is None:
            return None
        validate_node(node, set(), set())
        return loader.construct_document(node)
    finally:
        loader.dispose()


def deep_merge(previous: Any, next_value: Any) -> Any:
    if not isinstance(previous, dict) or not isinstance(next_value, dict):
        return next_value
    merged = previous.copy()
    for key, value in next_value.items():
        merged[key] = deep_merge(merged.get(key), value)
    return merged


def merge_files(input_files: str, workspace: Path) -> str:
    files = [line.strip() for line in input_files.splitlines() if line.strip()]
    if not files:
        raise ValueError("The files input must contain at least one YAML file path")
    merged: Any = None
    for file in files:
        path = Path(file)
        if not path.is_absolute():
            path = workspace / path
        try:
            value = parse_yaml(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError, ValueError, RecursionError) as error:
            raise ValueError(f'Unable to load YAML file "{file}": {error}') from error
        merged = deep_merge(merged, value)
    try:
        return json.dumps(merged, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError) as error:
        raise ValueError(f"Unable to serialize merged configuration as JSON: {error}") from error


def write_output(path: Path, merged: str) -> None:
    delimiter = f"merge_yaml_{secrets.token_hex(16)}"
    while delimiter in merged:
        delimiter = f"merge_yaml_{secrets.token_hex(16)}"
    descriptor = os.open(path, os.O_WRONLY | os.O_APPEND)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
        output.write(f"merged-json<<{delimiter}\n{merged}\n{delimiter}\n")


def main() -> int:
    try:
        merged = merge_files(
            os.environ.get("INPUT_FILES", ""),
            Path(os.environ.get("GITHUB_WORKSPACE") or Path.cwd()),
        )
        output = os.environ.get("GITHUB_OUTPUT")
        if not output:
            raise ValueError("GITHUB_OUTPUT is required")
        write_output(Path(output), merged)
    except (OSError, UnicodeError, yaml.YAMLError, ValueError, RecursionError) as error:
        print(f"merge-yaml: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
