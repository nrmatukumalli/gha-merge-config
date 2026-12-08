import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from merge_yaml import deep_merge, merge_files, parse_yaml


class MergeTests(unittest.TestCase):
    def test_recursive_merge_arrays_falsy_values_and_no_mutation(self):
        base = parse_yaml("""
service:
  host: local
  port: 80
  labels: {app: demo, env: dev}
  ports: [80, 443]
  replicas: 2
  enabled: true
  note: original
  nullable: original
untouched: keep
""")
        override = parse_yaml("""
service:
  port: 8080
  labels: {env: prod}
  ports: [8080]
  replicas: 0
  enabled: false
  note: ""
  nullable: null
""")
        expected = {
            "service": {
                "host": "local", "port": 8080,
                "labels": {"app": "demo", "env": "prod"}, "ports": [8080],
                "replicas": 0, "enabled": False, "note": "", "nullable": None,
            },
            "untouched": "keep",
        }
        self.assertEqual(deep_merge(base, override), expected)
        self.assertEqual(base["service"]["port"], 80)
        self.assertNotIn("app", override["service"]["labels"])

    def test_type_changes_root_values_and_empty_documents(self):
        for base, override in [
            ("key: {nested: true}", "key: []"),
            ("key: false", "key: {nested: true}"),
            ("[1, 2]", "[3]"),
            ("key: value", "null"),
            ("key: value", ""),
        ]:
            with self.subTest(override=override):
                self.assertEqual(
                    deep_merge(parse_yaml(base), parse_yaml(override)),
                    parse_yaml(override),
                )

    def test_invalid_yaml_duplicate_keys_and_unsafe_tags(self):
        for source in [
            "key: [",
            "key: 1\nkey: 2",
            "key: 1\n---\nkey: 2",
            "1: value",
            "nested: [{1: value}]",
            "loop: &loop {child: *loop}",
            "key: !custom value",
            "key: !!python/object/apply:os.system ['echo unsafe']",
            "value: {<<: {key: 1, key: 2}}",
        ]:
            with self.subTest(source=source):
                with self.assertRaises((ValueError, yaml.YAMLError)):
                    parse_yaml(source)

    def test_aliases_and_yaml_merge_keys(self):
        value = parse_yaml("""
defaults: &defaults {host: local, port: 80}
service: {<<: *defaults, port: 8080}
copy: *defaults
""")
        self.assertEqual(value["service"], {"host": "local", "port": 8080})
        self.assertEqual(value["copy"], value["defaults"])

    def test_three_files_in_order_and_file_diagnostics(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            (workspace / "base.yaml").write_text("service: {host: local, port: 80}")
            (workspace / "env config.yml").write_text("service: {port: 8080}")
            final = workspace / "override.yaml"
            final.write_text("service: {port: 9000}")
            result = merge_files(f"base.yaml\r\n\n env config.yml \r\n{final}", workspace)
            self.assertEqual(parse_yaml(result), {"service": {"host": "local", "port": 9000}})
            (workspace / "bad.yaml").write_text("key: [")
            for files, diagnostic in [
                (" \n ", "at least one"),
                ("missing.yaml", 'Unable to load YAML file "missing.yaml"'),
                ("bad.yaml", 'Unable to load YAML file "bad.yaml"'),
            ]:
                with self.subTest(files=files):
                    with self.assertRaises(ValueError) as raised:
                        merge_files(files, workspace)
                    self.assertIn(diagnostic, str(raised.exception))

    def test_executable_github_output_and_failure_exit_codes(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            (workspace / "base.yaml").write_text("service: {host: local, port: 80}")
            (workspace / "override.yaml").write_text("service: {port: 8080}")
            output = workspace / "output"
            script = Path(__file__).with_name("merge_yaml.py")
            for files, output_path, diagnostic in [
                ("base.yaml\noverride.yaml", str(output), None),
                ("missing.yaml", str(output), "missing.yaml"),
                ("", str(output), "at least one"),
                ("base.yaml", "", "GITHUB_OUTPUT is required"),
                ("base.yaml", str(workspace / "missing-output"), "missing-output"),
                ("base.yaml", str(workspace), "Is a directory"),
            ]:
                with self.subTest(files=files, output=output_path):
                    output.write_text("existing-output=value\n")
                    result = subprocess.run(
                        [sys.executable, str(script)],
                        env={
                            **os.environ, "INPUT_FILES": files,
                            "GITHUB_WORKSPACE": str(workspace), "GITHUB_OUTPUT": output_path,
                        },
                        capture_output=True, text=True, check=False,
                    )
                    content = output.read_text()
                    if diagnostic is not None:
                        self.assertEqual(result.returncode, 1)
                        self.assertIn(diagnostic, result.stderr)
                        self.assertEqual(content, "existing-output=value\n")
                        continue
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, "")
                    lines = content.splitlines()
                    self.assertEqual(lines[0], "existing-output=value")
                    self.assertTrue(lines[1].startswith("merged-yaml<<"))
                    delimiter = lines[1].split("<<", 1)[1]
                    self.assertEqual(lines[-1], delimiter)
                    self.assertEqual(
                        parse_yaml("\n".join(lines[2:-1])),
                        {"service": {"host": "local", "port": 8080}},
                    )


if __name__ == "__main__":
    unittest.main()
