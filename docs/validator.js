/*
  The same rules as src/mcp_config_validator/validate.py, for the browser.
  tests/cases.json holds the expected result for both, and tests/test_parity.py
  fails when they disagree.

  It has its own JSON parser because JSON.parse hides duplicate names and does not
  say where a value sits in the file, which the page needs to mark the right line.
*/
(function (root) {
  "use strict";

  const SPACE = "[ \\t\\r\\n\\f\\v\\u00a0]";
  const HAS_SPACE = new RegExp(SPACE);
  const OUTER_SPACE = new RegExp(`^${SPACE}+|${SPACE}+$`, "g");
  const PATH_START = /^(?:[A-Za-z]:[\\/]|[\\/]|\.{1,2}[\\/]|~[\\/]|\$\{)/;
  const FLAG = new RegExp(`${SPACE}--?[A-Za-z]`);
  const SECOND_PATH = new RegExp(`${SPACE}(?:[A-Za-z]:[\\\\/]|[\\\\/]|\\.{1,2}[\\\\/]|~[\\\\/])`);
  const PROGRAM_END = /\.(?:exe|cmd|bat|com)$/i;
  const PROGRAM_THEN_MORE = new RegExp(`\\.(?:exe|cmd|bat|com)${SPACE}`, "i");
  const VARIABLE = /\$\{[^}]*\}/g;
  const URL_PARTS = /^(https?):\/\/([^/?#]*)/i;
  const URL_FORBIDDEN = /[\x00-\x20\x7f\u00a0]/;
  const HOST = /^(\[[0-9A-Fa-f:.]+\]|[^:\[\]<>^|\\"`{}%@]+)(?::([0-9]*))?$/;
  const LOOPBACK = /^(?:(?:.+\.)?localhost|127(?:\.[0-9]{1,3}){3}|\[::1\])$/i;
  // Parsers give up at different depths, so both validators stop at the same one.
  const MAX_DEPTH = 100;
  const WARNINGS = new Set([
    "no_servers", "transport_conflict", "command_ambiguous", "url_http",
    "field_without_command", "field_without_url",
  ]);

  class JsonError extends Error {
    constructor(message, offset) {
      super(message);
      this.offset = offset;
    }
  }

  // Each node is { type, start, end } plus value, items, or members and duplicates.
  // members is a Map of name to { keyStart, value }, holding the last definition of each name.
  function parse(text) {
    let at = text.startsWith("\ufeff") ? 1 : 0;
    let depth = 0;
    const fail = (message, offset = at) => { throw new JsonError(message, offset); };

    function skipSpace() {
      while (at < text.length && " \t\n\r".includes(text[at])) at += 1;
    }

    function string() {
      const start = at;
      at += 1;
      for (;;) {
        if (at >= text.length) fail("This text has no closing quote", start);
        const char = text[at];
        if (char === '"') break;
        if (char < " ") fail("This text has no closing quote on the same line", start);
        if (char === "\\") {
          const escape = /^\\(?:["\\/bfnrt]|u[0-9A-Fa-f]{4})/.exec(text.slice(at, at + 6));
          if (!escape) fail("A single backslash is not allowed here; write \\\\ instead");
          at += escape[0].length;
        } else {
          at += 1;
        }
      }
      at += 1;
      return { type: "string", start, end: at, value: JSON.parse(text.slice(start, at)) };
    }

    function object() {
      const node = { type: "object", start: at, members: new Map(), duplicates: [] };
      at += 1;
      skipSpace();
      if (text[at] !== "}") {
        for (;;) {
          skipSpace();
          if (text[at] === "}") fail("Remove the comma before this closing bracket");
          if (at >= text.length) fail("The file ends before this bracket is closed", node.start);
          if (text[at] !== '"') fail("Expected a name in double quotes");
          const key = string();
          skipSpace();
          if (text[at] !== ":") fail("Expected a colon after the name");
          at += 1;
          const child = value();
          const entry = { keyStart: key.start, value: child };
          if (node.members.has(key.value)) {
            const known = node.duplicates.find((item) => item.key === key.value);
            if (known) known.keyStart = key.start;
            else node.duplicates.push({ key: key.value, keyStart: key.start });
          }
          node.members.set(key.value, entry);
          skipSpace();
          if (text[at] === "}") break;
          if (at >= text.length) fail("The file ends before this bracket is closed", node.start);
          if (text[at] !== ",") fail("Expected a comma or a closing bracket");
          at += 1;
        }
      }
      at += 1;
      node.end = at;
      return node;
    }

    function list() {
      const node = { type: "list", start: at, items: [] };
      at += 1;
      skipSpace();
      if (text[at] !== "]") {
        for (;;) {
          skipSpace();
          if (text[at] === "]") fail("Remove the comma before this closing bracket");
          if (at >= text.length) fail("The file ends before this bracket is closed", node.start);
          node.items.push(value());
          skipSpace();
          if (text[at] === "]") break;
          if (at >= text.length) fail("The file ends before this bracket is closed", node.start);
          if (text[at] !== ",") fail("Expected a comma or a closing bracket");
          at += 1;
        }
      }
      at += 1;
      node.end = at;
      return node;
    }

    function value() {
      skipSpace();
      const start = at;
      if (at >= text.length) fail("The file ends where a value should be");
      if (text[at] === "{" || text[at] === "[") {
        depth += 1;
        if (depth > MAX_DEPTH) fail("The file is nested too deeply");
        const node = text[at] === "{" ? object() : list();
        depth -= 1;
        return node;
      }
      if (text[at] === '"') return string();
      if (text[at] === "'") fail("Use double quotes instead of single quotes");
      if (text[at] === "/") fail("Comments are not allowed in JSON");
      for (const [word, type] of [["true", "boolean"], ["false", "boolean"], ["null", "null"]]) {
        if (text.startsWith(word, at)) {
          at += word.length;
          return { type, start, end: at };
        }
      }
      const number = /-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?/y;
      number.lastIndex = at;
      if (!number.test(text)) fail("Expected a value: text in double quotes, a number, a list or an object");
      at = number.lastIndex;
      return { type: "number", start, end: at };
    }

    skipSpace();
    if (at >= text.length) fail("The file is empty");
    const node = value();
    skipSpace();
    if (at < text.length) {
      fail(text[at] === "/" ? "Comments are not allowed in JSON" : "Nothing may follow the closing bracket");
    }
    return node;
  }

  // Escapes the same characters as _quote in validate.py.
  const CONTROL = /[\x7f-\x9f\u2028-\u202e\u2066-\u2069]/g;
  const quote = (text) => JSON.stringify(text)
    .replace(CONTROL, (char) => `\\u${char.charCodeAt(0).toString(16).padStart(4, "0")}`);

  function join(path) {
    return path.reduce((text, part) => {
      if (typeof part === "number") return `${text}[${part}]`;
      return text ? `${text}.${part}` : part;
    }, "");
  }

  function describe(path) {
    if (path[0] === "mcpServers" && path.length > 1) {
      const server = `server ${quote(path[1])}`;
      return path.length > 2 ? `${server}: ${quote(join(path.slice(2)))}` : server;
    }
    return quote(join(path));
  }

  // start is the offset in the text where the problem sits.
  function finding(code, path, message, start) {
    return { severity: WARNINGS.has(code) ? "WARN" : "ERROR", code, path, message, start };
  }

  function findDuplicates(node, path, findings) {
    if (node.type === "object") {
      for (const { key, keyStart } of node.duplicates) {
        const where = [...path, key];
        findings.push(finding("duplicate_key", where,
          `${describe(where)} is defined more than once; only the last one is used`, keyStart));
      }
      for (const [key, entry] of node.members) findDuplicates(entry.value, [...path, key], findings);
    } else if (node.type === "list") {
      node.items.forEach((item, index) => findDuplicates(item, [...path, index], findings));
    }
  }

  function commandProblem(command) {
    const text = command.replace(OUTER_SPACE, "");
    if (!HAS_SPACE.test(text)) return null;
    const isPath = PATH_START.test(text);
    const hasFlag = FLAG.test(text);
    if (SECOND_PATH.test(text) || PROGRAM_THEN_MORE.test(text)) return "command_shell_string";
    if (PROGRAM_END.test(text) && (isPath || !hasFlag)) {
      return isPath && !hasFlag ? null : "command_ambiguous";
    }
    if (hasFlag || !isPath) return "command_shell_string";
    return HAS_SPACE.test(text.split(/[\\/]/).pop()) ? "command_ambiguous" : null;
  }

  function urlProblem(url) {
    if (URL_FORBIDDEN.test(url.replace(VARIABLE, ""))) return "url_format";
    // Cursor fills the variable in later, so there is nothing to check yet.
    if (url.startsWith("${")) return null;
    const match = URL_PARTS.exec(url.replace(VARIABLE, "1"));
    if (!match) return "url_format";
    const hostMatch = HOST.exec(match[2].slice(match[2].lastIndexOf("@") + 1));
    if (!hostMatch) return "url_format";
    const [, host, port] = hostMatch;
    if (host.startsWith(".") || host.includes("..")) return "url_format";
    if (port && (port.length > 5 || Number(port) > 65535)) return "url_format";
    const original = URL_PARTS.exec(url);
    const hostIsVariable = original !== null && original[2].includes("${");
    if (match[1].toLowerCase() === "http" && !hostIsVariable && !LOOPBACK.test(host)) return "url_http";
    return null;
  }

  function validateServer(name, entry, findings) {
    const server = entry.value;
    const isBlank = (text) => text.replace(OUTER_SPACE, "") === "";

    function add(code, problem, field = [], start = entry.keyStart) {
      const path = ["mcpServers", name, ...field];
      findings.push(finding(code, path, `${describe(path)}${field.length ? " " : ": "}${problem}`, start));
    }

    if (isBlank(name)) add("server_name", "the name must not be blank");
    if (server.type !== "object") {
      add("server_type", `must be an object (got ${server.type})`);
      return;
    }

    const field = (key) => server.members.get(key);
    const command = field("command");
    const url = field("url");
    if (!command && !url) add("missing_transport", 'must set "command" or "url"');
    if (command && url) add("transport_conflict", 'sets both "command" and "url"; keep only one');

    if (command) {
      const report = (code, problem) => add(code, problem, ["command"], command.keyStart);
      if (command.value.type !== "string") {
        report("command_type", `must be a string (got ${command.value.type})`);
      } else if (isBlank(command.value.value)) {
        report("empty_command", "must not be blank");
      } else {
        const code = commandProblem(command.value.value);
        if (code === "command_shell_string") {
          report(code, 'holds a whole command line; keep the program in "command" and move the rest to "args"');
        } else if (code === "command_ambiguous") {
          report(code, 'contains a space; if part of it is an argument, move that part to "args"');
        }
      }
    }

    const args = field("args");
    if (args) {
      if (url && !command) add("field_without_command", 'only works together with "command"', ["args"], args.keyStart);
      if (args.value.type !== "list") {
        add("args_type", `must be a list of strings (got ${args.value.type})`, ["args"], args.keyStart);
      } else {
        args.value.items.forEach((item, index) => {
          if (item.type !== "string") {
            add("args_item_type", `must be a string (got ${item.type})`, ["args", index], item.start);
          }
        });
      }
    }

    if (url) {
      const report = (code, problem) => add(code, problem, ["url"], url.keyStart);
      if (url.value.type !== "string") {
        report("url_type", `must be a string (got ${url.value.type})`);
      } else {
        const code = urlProblem(url.value.value);
        if (code === "url_format") report(code, "must be a full address, such as https://example.com/mcp");
        else if (code === "url_http") report(code, "uses http, so traffic is not encrypted; use https");
      }
    }

    const headers = field("headers");
    if (headers) {
      if (command && !url) add("field_without_url", 'only works together with "url"', ["headers"], headers.keyStart);
      if (headers.value.type !== "object") {
        add("headers_type", `must be an object (got ${headers.value.type})`, ["headers"], headers.keyStart);
      } else {
        for (const [key, header] of headers.value.members) {
          if (isBlank(key)) add("header_name", "has a blank header name", ["headers", key], header.keyStart);
          if (header.value.type !== "string") {
            add("header_value_type", `must be a string (got ${header.value.type})`, ["headers", key], header.keyStart);
          }
        }
      }
    }

    const env = field("env");
    if (env) {
      if (env.value.type !== "object") {
        add("env_type", `must be an object (got ${env.value.type})`, ["env"], env.keyStart);
      } else {
        for (const [key, variable] of env.value.members) {
          if (variable.value.type !== "string") {
            add("env_value_type", `must be a string (got ${variable.value.type})`, ["env", key], variable.keyStart);
          }
        }
      }
    }

    const envFile = field("envFile");
    if (envFile && url && !command) {
      add("field_without_command", 'only works together with "command"', ["envFile"], envFile.keyStart);
    }
  }

  function check(text) {
    let config;
    try {
      config = parse(text);
    } catch (error) {
      if (!(error instanceof JsonError)) throw error;
      return { findings: [finding("invalid_json", [], error.message, error.offset)], serverCount: 0 };
    }

    const findings = [];
    if (config.type !== "object") {
      findings.push(finding("root_type", [], "the file must contain a JSON object", config.start));
      return { findings, serverCount: 0 };
    }
    findDuplicates(config, [], findings);
    const servers = config.members.get("mcpServers");
    if (!servers) {
      findings.push(finding("missing_mcp_servers", [], 'missing required key "mcpServers"', config.start));
      return { findings, serverCount: 0 };
    }
    if (servers.value.type !== "object") {
      findings.push(finding("mcp_servers_type", ["mcpServers"],
        `"mcpServers" must be an object of named servers (got ${servers.value.type})`, servers.keyStart));
      return { findings, serverCount: 0 };
    }
    const named = servers.value.members;
    if (named.size === 0) {
      findings.push(finding("no_servers", ["mcpServers"], '"mcpServers" is empty', servers.keyStart));
    }
    for (const [name, entry] of named) validateServer(name, entry, findings);
    return { findings, serverCount: named.size };
  }

  const api = { check };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.McpConfigValidator = api;
})(typeof self === "undefined" ? this : self);
