# MCP Config Validator

[![ci](https://github.com/mohabdelkarim/mcp_config_validator/actions/workflows/ci.yml/badge.svg)](https://github.com/mohabdelkarim/mcp_config_validator/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)

**Free Cursor `mcp.json` validator** for Model Context Protocol (`mcpServers`) configs.

Catch mistakes before you restart the editor: a whole command line in `command`, `args` as a string instead of a list, a server defined twice, incomplete addresses, and wrong `env` or `headers` values. The website shows each mistake beside its line, with the fix.

**Try it in the browser:** [mohabdelkarim.github.io/mcp_config_validator](https://mohabdelkarim.github.io/mcp_config_validator/)

From the creator of [AI Tool Drop](https://mohaabdelkarim.gumroad.com/) ·
[mohabdelkarim.com](https://www.mohabdelkarim.com/) ·
[@mohabdelkarim](https://github.com/mohabdelkarim)

## Quick tour

Paste `{"mcpServers":{"demo":{"command":"node","args":"demo.js"}}}` into the validator. Replace the string with `["demo.js"]` and check again. Your file stays in the browser tab. For files with real keys, you can also use the command line.

<details>
<summary>Preview MCP Config Validator</summary>

![MCP Config Validator interface](.github/tour.png)

</details>

For versioned configurations across several project types, see [stackmind](https://github.com/mohabdelkarim/stackmind).

## Why this exists

Cursor reads `.cursor/mcp.json` (project) or `~/.cursor/mcp.json` (global). A small mistake in the JSON can stop a server from loading, and you only find out after a restart. This tool checks the structure of the file first.

## Install

```bash
pip install git+https://github.com/mohabdelkarim/mcp_config_validator.git
```

Or from a clone:

```bash
pip install -e ".[dev]"
```

## CLI

```bash
mcp_config_validator path/to/mcp.json
mcp_config_validator .cursor/mcp.json
python -m mcp_config_validator path/to/mcp.json
type mcp.json | mcp_config_validator -
```

| Result | Exit code | With `--strict` |
| --- | --- | --- |
| No problems | 0 | 0 |
| Only warnings | 0 | 1 |
| Errors, or the file can't be read | 1 | 1 |

Messages name the server and the field, but never print the values of `args`, `env` or `headers`.

### In GitHub Actions

```yaml
- uses: actions/setup-python@v5
  with:
    python-version: "3.13"
- run: pip install git+https://github.com/mohabdelkarim/mcp_config_validator.git
- run: mcp_config_validator .cursor/mcp.json --strict
```

### Common mistake it catches

Broken (one shell string in `command`):

```json
{
  "mcpServers": {
    "filesystem": {
      "command": "npx -y @modelcontextprotocol/server-filesystem /tmp"
    }
  }
}
```

```text
ERROR server "filesystem": "command" holds a whole command line; keep the program in "command" and move the rest to "args"
FAIL  1 server(s) checked, 1 error(s), 0 warning(s)
```

Fixed:

```json
{
  "mcpServers": {
    "filesystem": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "/tmp"]
    }
  }
}
```

## What it checks

- The file is valid JSON and defines no name twice
- `mcpServers` is an object of named servers
- Each server has a `command` or a `url`, not both
- `command` holds only the program, and paths with spaces are fine
- `args` is a list of text values
- `url` is a full address. `http` gives a warning, except on your own computer
- `headers` and `env` are objects with text values
- Variables such as `${env:NAME}` are accepted

Fields it doesn't know are left alone. The [website](https://mohabdelkarim.github.io/mcp_config_validator/#rules) lists every rule with its code.

It makes no network requests and doesn't install packages or start servers, so it can't tell you whether a server runs. Use the [MCP Inspector](https://modelcontextprotocol.io/docs/tools/inspector) for that.

## Development

The rules exist twice: in `src/mcp_config_validator/validate.py` and in `docs/validator.js`. Add a case to `tests/cases.json` for every change. The tests run each case through both and compare the answers.

```bash
pip install -e ".[dev,browser]"
playwright install chromium
pytest
```

See [CHANGELOG.md](CHANGELOG.md) for what changed in each version.

## License

MIT © MOHAbdelkarim. The website's fonts use the [SIL Open Font License](docs/fonts/OFL.txt).
