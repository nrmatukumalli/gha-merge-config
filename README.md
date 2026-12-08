# Deep Merge YAML

A Python-based Docker GitHub Action. Merge YAML files in sequence and retrieve
the resulting YAML from the `merged-yaml` step output.

## Usage

After publishing this repository and creating a `v1` tag:

```yaml
jobs:
  configure:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Merge configuration
        id: config
        uses: nrmatukumalli/gha-merge-config@v1
        with:
          files: |
            config/base.yaml
            config/production.yaml
            config/overrides.yaml
      - name: Save merged YAML
        shell: bash
        env:
          MERGED_YAML: ${{ steps.config.outputs.merged-yaml }}
        run: printf '%s' "$MERGED_YAML" > merged.yaml
```

Use `uses: ./` from a checkout of this repository. Pin actions to full commit
SHAs for production. Pass the output through an environment variable rather
than interpolating YAML directly into a shell command.

Docker actions require a Linux runner with Docker available. Consumers do not
need Python or PyYAML installed on the host.

## Interface

| Name          | Direction      | Description                                                                                                                                                |
| ------------- | -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `files`       | Required input | Ordered file paths, one per line. Relative paths resolve against `GITHUB_WORKSPACE`; absolute paths also work. Blank lines are ignored. No glob expansion. |
| `merged-yaml` | Output         | Serialized merged YAML document with a trailing newline.                                                                                                   |

## Merge rules

- Later files override earlier files.
- Mappings merge recursively; untouched keys remain.
- Arrays are replaced, not concatenated or merged by index.
- Scalars, `null`, and values of different types replace previous values.
- `false`, `0`, and empty strings are valid overrides.
- Root mappings, arrays, and scalars are supported. An empty document represents
  `null` and replaces previous content.
- Parsing uses PyYAML's safe loader and its YAML 1.1 scalar resolution rules:
  quote strings such as `yes`, `no`, `on`, and `off`.
- Mapping keys must be strings. Duplicate keys, multiple documents per file,
  cyclic aliases, unsafe or unsupported tags, malformed YAML, and unreadable
  files fail with a nonzero exit and no merged output.
- Ordinary aliases and YAML `<<` merge keys are supported. Comments, formatting,
  and original anchor names are not preserved.
- Output is a GitHub Actions step output, not a file artifact. GitHub output
  size limits and secret-output filtering apply. Do not log sensitive config.

Example inputs:

```yaml
# base.yaml
service:
  host: localhost
  port: 80
  labels: { app: demo, env: dev }
  ports: [80, 443]
```

```yaml
# production.yaml
service:
  port: 8080
  labels: { env: prod }
  ports: [8080]
```

Result:

```yaml
service:
  host: localhost
  port: 8080
  labels:
    app: demo
    env: prod
  ports:
    - 8080
```

## Development

Requires Python 3.15+; Docker is needed to validate the container.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
docker build -t gha-merge-config .
```

Run the Docker action locally with files in the current directory:

```sh
touch github-output.txt
docker run --rm \
  -v "$PWD:/workspace" \
  -e GITHUB_WORKSPACE=/workspace \
  -e GITHUB_OUTPUT=/workspace/github-output.txt \
  -e INPUT_FILES="$(printf 'config/base.yaml\nconfig/production.yaml')" \
  gha-merge-config
```

The output file receives GitHub's multiline output format, not plain YAML.
CI runs the Python tests and exercises the Docker action, verifying its exact
merged output.
