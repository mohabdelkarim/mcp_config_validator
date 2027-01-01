# Changelog

## 0.2.1

- Installing keeps working after 18 February 2027, when setuptools stops accepting the old way of naming the license. Earlier versions may fail to install from that date.
- On the website, a long line no longer slides over the line numbers when you scroll it sideways.
- The website and the command line both reject files nested more than 100 levels deep.
- A folder name with a space and a dash, such as `C:/Work -old/run.exe`, is now a warning instead of an error.
- Control characters in names are escaped, so a file can't change the colors or text of your terminal.
- New option `--version`. The Python package now includes its type hints.

## 0.2.0

The website and the command line now give the same answer for the same file. Tests compare them on every change.

### Files that were judged wrongly

- A `url` without a host, such as `https://`, or with an invalid port is now an error.
- A program path with spaces, such as `C:/Program Files/node.exe`, is no longer an error.
- A whole command line in `command` is now an error even when `args` is present.
- A `null` value is now an error in the command line too, as it was on the website.
- A name defined twice is now an error. Before, the first definition was lost without a word.
- `NaN` and `Infinity` are now rejected by the command line, because they are not valid JSON.
- A `url` that starts with a variable, such as `${env:MCP_URL}`, is accepted.
- `http` addresses on your own computer, such as `http://localhost:3000/mcp`, no longer give a warning.

### New checks

- `headers`: must be an object with names and text values.
- Warnings for an empty `mcpServers`, for `command` together with `url`, and for fields that belong to the other kind of server.

### Command line

- `--strict` prints `FAIL` when warnings make it exit with 1.
- A file that is not UTF-8 gives a short message instead of a traceback. A byte order mark is accepted.

### Website

- New design: each problem appears beside its line, with the fix. On a phone it appears under the line.
- An old result disappears as soon as the text changes.
- Example, Clear and Format can be undone.
- The page no longer scrolls sideways on phones.
- The browser blocks the page from sending data anywhere.

### Python library

- `check(text)` returns the findings and the number of servers.
- Each `Finding` has a `path`, such as `("mcpServers", "demo", "args")`.
- `format_report()` leaves out the number of servers when you don't pass it. Before, it guessed.
- A malformed address has the code `url_format`. `url_type` now only means that the value is not text.

## 0.1.0

First release.
