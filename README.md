# Deep Merge YAML

A Python-based Docker GitHub Action. Merge YAML files in sequence and retrieve
the resulting JSON from the `merged-json` step output. GitHub Actions outputs
are strings; use `fromJSON` to access the merged object in downstream steps or jobs.
This replaces the previous `merged-yaml` output; update consumers accordingly.

## Usage

After publishing this repository and creating a `v1` tag:

```yaml
jobs:
  configure:
    runs-on: ubuntu-latest
    outputs:
      config: ${{ steps.config.outputs.merged-json }}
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
      - name: Consume merged JSON in a step
        shell: bash
        env:
          MERGED_JSON: ${{ steps.config.outputs.merged-json }}
          SERVICE_PORT: ${{ fromJSON(steps.config.outputs.merged-json).service.port }}
        run: |
          printf '%s' "$MERGED_JSON" > merged.json
          printf 'Service port: %s\n' "$SERVICE_PORT"
  deploy:
    needs: configure
    runs-on: ubuntu-latest
    steps:
      - name: Consume merged JSON in another job
        shell: bash
        env:
          SERVICE_HOST: ${{ fromJSON(needs.configure.outputs.config).service.host }}
        run: printf 'Service host: %s\n' "$SERVICE_HOST"
```

Use `uses: ./` from a checkout of this repository. Pin actions to full commit
SHAs for production. Pass the output through an environment variable rather

than interpolating JSON directly into a shell command.

Docker actions require a Linux runner with Docker available. Consumers do not
need Python or PyYAML installed on the host.

## Interface

| Name          | Direction      | Description                                                                                                                                                |
| ------------- | -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `files`       | Required input | Ordered file paths, one per line. Relative paths resolve against `GITHUB_WORKSPACE`; absolute paths also work. Blank lines are ignored. No glob expansion. |
| `merged-json` | Output         | Compact JSON string representing the merged configuration. Use `fromJSON` to deserialize it.                                                               |
|               |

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
- Values not representable in JSON (such as unquoted YAML dates, sets, binary
  values, NaN, and infinity) fail explicitly instead of being silently converted.
  Quote dates to preserve them as strings.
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

```json
{
  "service": {
    "host": "localhost",
    "port": 8080,
    "labels": { "app": "demo", "env": "prod" },
    "ports": [8080]
  }
}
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

The output file receives GitHub's multiline output format, not a plain JSON file.
Python tests verify JSON types, serialization failures, and downstream process
consumption. CI exercises the Docker action and verifies `fromJSON` consumption
in both a downstream step and a separate job.
