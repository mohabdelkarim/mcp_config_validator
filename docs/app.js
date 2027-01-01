(function () {
  "use strict";

  const EXAMPLE = `{
  "mcpServers": {
    "browser": {
      "command": "npx",
      "args": "-y some-package"
    },
    "docs": {
      "url": "http://example.com/mcp",
      "headers": 42
    }
  }
}`;
  const NOTES_AT_ONCE = 50;
  const RECHECK_DELAY = 800;

  // A short title for each rule, and how to fix it.
  // Text between backticks is shown as code.
  const HELP = {
    invalid_json: ["This is not valid JSON", null],
    root_type: ["The file must be one object", "Start with `{` and end with `}`."],
    missing_mcp_servers: ["`mcpServers` is missing", "Put your servers inside `\"mcpServers\": { }`."],
    mcp_servers_type: ["`mcpServers` must be an object", "Write `{ \"name\": { } }`, with one entry for each server."],
    no_servers: ["There are no servers yet", "Add one inside `mcpServers`."],
    duplicate_key: ["This name is used twice", "Only the last one counts, so the others are lost. Rename or remove one."],
    server_name: ["This server has no name", "Put a name between the quotes."],
    server_type: ["A server must be an object", "Write `{ \"command\": \"node\" }` or `{ \"url\": \"https://…\" }`."],
    missing_transport: ["This server can’t be reached", "Add a `command` to start it on your computer, or a `url` to connect to it."],
    transport_conflict: ["Both `command` and `url` are set", "Keep `command` for a server on your computer, or `url` for a remote one."],
    command_type: ["The command must be text", "Write the program name in quotes, such as `\"npx\"`."],
    empty_command: ["The command is blank", "Write the program that starts the server, such as `npx`."],
    command_shell_string: ["Arguments belong in `args`", "Keep only the program in `command` and list the rest in `args`."],
    command_ambiguous: ["This space could be a mistake", "If it is part of the path, leave it. If it starts an argument, move that part to `args`."],
    args_type: ["Arguments must be a list", "Put each argument in quotes inside `[ ]`."],
    args_item_type: ["Each argument must be text", "Put it in quotes, such as `\"3000\"`."],
    url_type: ["The address must be text", "Write it in quotes, such as `\"https://example.com/mcp\"`."],
    url_format: ["This address is not complete", "Use a full address without spaces, such as `https://example.com/mcp`."],
    url_http: ["The connection is not encrypted", "Use `https` for a server outside your computer."],
    headers_type: ["Headers must be an object", "Write `{ \"Name\": \"value\" }`."],
    header_name: ["This header has no name", "Put a name between the quotes."],
    header_value_type: ["A header value must be text", "Put the value in quotes."],
    env_type: ["`env` must be an object", "Write `{ \"NAME\": \"value\" }`."],
    env_value_type: ["An `env` value must be text", "Put it in quotes, even if it is a number or true."],
    field_without_command: ["This only works with `command`", "It belongs to servers that run on your computer. Remove it."],
    field_without_url: ["This only works with `url`", "It belongs to remote servers. To pass a key to a `command`, use `env`."],
  };

  const byId = (id) => document.getElementById(id);
  const tool = byId("tool");
  const config = byId("config");
  const editor = byId("editor");
  const review = byId("review");
  const notes = byId("notes");
  const bands = byId("bands");
  const numbers = byId("numbers");
  const status = byId("status");
  const undoButton = byId("undo");
  const checkButton = byId("check");
  const narrow = window.matchMedia("(max-width: 900px)");

  let result = null; // null while the text has changed since the last check
  let showAll = false;
  let isExample = false;
  let undoText = null;
  let timer = 0;

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function withCode(tag, text) {
    const node = element(tag);
    text.split("`").forEach((part, index) => {
      if (part) node.append(index % 2 ? element("code", "", part) : part);
    });
    return node;
  }

  const count = (number, word) => `${number} ${word}${number === 1 ? "" : "s"}`;
  const level = (finding) => (finding.severity === "ERROR" ? "error" : "warn");

  function lineStarts(text) {
    const starts = [0];
    for (let at = text.indexOf("\n"); at !== -1; at = text.indexOf("\n", at + 1)) starts.push(at + 1);
    return starts;
  }

  function lineOf(offset, starts) {
    let low = 0;
    let high = starts.length - 1;
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if (starts[middle] <= offset) low = middle;
      else high = middle - 1;
    }
    return low;
  }

  // Simple command lines can be split safely. Quotes, backslashes and $ need a person.
  function splitExample(finding) {
    if (finding.code !== "args_type" && finding.code !== "command_shell_string") return null;
    let server;
    try {
      server = JSON.parse(config.value).mcpServers[finding.path[1]];
    } catch {
      return null;
    }
    const text = finding.code === "args_type" ? server.args : server.command;
    if (typeof text !== "string" || !text.trim() || text.length > 120 || /["'\\$`]/.test(text)) return null;
    const list = (words) => `[${words.map((word) => JSON.stringify(word)).join(", ")}]`;
    const words = text.trim().split(/\s+/);
    if (finding.code === "args_type") return [`"args": ${list(words)}`];
    if ("args" in server || /^(?:[A-Za-z]:|[./~])/.test(words[0])) return null;
    return [`"command": ${JSON.stringify(words[0])},`, `"args": ${list(words.slice(1))}`];
  }

  function noteFor(finding, line, tag) {
    const [title, fix] = HELP[finding.code];
    const note = element(tag, `note ${level(finding)}`);
    note.append(withCode("h3", title));
    const example = splitExample(finding);
    if (example) {
      note.append(element("p", "", "Write it like this:"));
      for (const row of example) {
        const paragraph = element("p");
        paragraph.append(element("code", "", row));
        note.append(paragraph);
      }
    } else {
      note.append(fix ? withCode("p", fix) : element("p", "", `${finding.message}.`));
    }
    const go = element("button", "plain place", `${finding.severity === "ERROR" ? "Error" : "Warning"} on line ${line + 1}`);
    go.type = "button";
    go.setAttribute("aria-label", `${go.textContent}, edit this line`);
    go.addEventListener("click", () => editLine(line));
    note.append(go);
    return note;
  }

  function editLine(line) {
    showEditor();
    const starts = lineStarts(config.value);
    const end = line + 1 < starts.length ? starts[line + 1] - 1 : config.value.length;
    config.focus({ preventScroll: true });
    config.setSelectionRange(starts[line], end);
    config.scrollLeft = 0;
    const row = parseFloat(getComputedStyle(config).lineHeight);
    const top = config.getBoundingClientRect().top + window.scrollY + line * row;
    if (top < window.scrollY + 40 || top > window.scrollY + window.innerHeight - 120) {
      window.scrollTo({ top: top - window.innerHeight / 3 });
    }
  }

  function showEditor() {
    review.hidden = true;
    editor.hidden = false;
    checkButton.textContent = "Check file";
    resize();
  }

  // The box grows with the file, so the line numbers and notes always stay beside their lines.
  function resize() {
    const lines = lineStarts(config.value).length;
    numbers.textContent = Array.from({ length: lines }, (_, index) => index + 1).join("\n");
    const scroll = window.scrollY;
    config.style.height = "auto";
    config.style.height = `${config.scrollHeight + config.offsetHeight - config.clientHeight}px`;
    if (window.scrollY !== scroll) window.scrollTo({ top: scroll });
  }

  function moreButton(hidden) {
    const button = element("button", "", `Show ${count(hidden, "more problem")}`);
    button.type = "button";
    button.addEventListener("click", () => {
      showAll = true;
      draw();
    });
    return button;
  }

  function draw() {
    const isNarrow = narrow.matches;
    tool.classList.toggle("narrow", isNarrow);
    tool.classList.toggle("wide", !isNarrow);
    notes.replaceChildren();
    notes.style.minHeight = "";
    bands.replaceChildren();
    review.replaceChildren();
    notes.hidden = isNarrow;
    showEditor();
    if (!result || result.findings.length === 0) return;

    const starts = lineStarts(config.value);
    const placed = result.findings
      .map((finding) => ({ finding, line: lineOf(finding.start, starts) }))
      .sort((a, b) => a.line - b.line);
    const shown = showAll ? placed : placed.slice(0, NOTES_AT_ONCE);
    const hiddenCount = placed.length - shown.length;
    const levels = new Map();
    for (const { finding, line } of placed) {
      if (levels.get(line) !== "error") levels.set(line, level(finding));
    }

    if (isNarrow) drawReview(shown, hiddenCount, levels, starts);
    else drawMargin(shown, hiddenCount, levels);
  }

  function drawMargin(shown, hiddenCount, levels) {
    const style = getComputedStyle(config);
    const row = parseFloat(style.lineHeight);
    const padding = parseFloat(style.paddingTop);
    for (const [line, name] of levels) {
      const band = element("div", `band ${name}`);
      band.style.top = `${padding + line * row}px`;
      bands.append(band);
    }
    const nodes = shown.map(({ finding, line }) => noteFor(finding, line, "li"));
    notes.append(...nodes);
    const heights = nodes.map((node) => node.offsetHeight);
    let free = 0;
    nodes.forEach((node, index) => {
      const top = Math.max(free, padding + shown[index].line * row);
      node.style.top = `${top}px`;
      free = top + heights[index];
    });
    if (hiddenCount) {
      const more = element("li", "more");
      more.style.top = `${free}px`;
      more.append(moreButton(hiddenCount));
      notes.append(more);
      free += more.offsetHeight;
    }
    notes.style.minHeight = `${free}px`;
  }

  function drawReview(shown, hiddenCount, levels, starts) {
    const text = config.value;
    const lastLine = hiddenCount ? shown[shown.length - 1].line : starts.length - 1;
    const notesByLine = new Map();
    for (const item of shown) {
      if (!notesByLine.has(item.line)) notesByLine.set(item.line, []);
      notesByLine.get(item.line).push(item.finding);
    }
    for (let line = 0; line <= lastLine; line += 1) {
      const end = line + 1 < starts.length ? starts[line + 1] - 1 : text.length;
      const row = element("div", `row ${levels.get(line) || ""}`);
      const number = element("span", "", String(line + 1));
      number.setAttribute("aria-hidden", "true");
      row.append(number, element("code", "", text.slice(starts[line], end)));
      review.append(row);
      for (const finding of notesByLine.get(line) || []) review.append(noteFor(finding, line, "div"));
    }
    if (hiddenCount) {
      const more = element("div", "more");
      more.append(moreButton(hiddenCount));
      review.append(more);
    }
    editor.hidden = true;
    review.hidden = false;
    checkButton.textContent = "Edit file";
  }

  function setStatus(text, state) {
    status.textContent = text;
    status.dataset.state = state || "";
  }

  function summary() {
    const errors = result.findings.filter((finding) => finding.severity === "ERROR").length;
    const warnings = result.findings.length - errors;
    if (result.findings.some((finding) => finding.code === "invalid_json")) {
      return "The file can’t be read yet: 1 error";
    }
    const servers = count(result.serverCount, "server");
    if (!errors && !warnings) return `No problems found in ${servers}`;
    const parts = [];
    if (errors) parts.push(count(errors, "error"));
    if (warnings) parts.push(count(warnings, "warning"));
    return `${parts.join(" and ")} in ${servers}`;
  }

  function check() {
    clearTimeout(timer);
    if (!config.value.trim()) {
      result = null;
      draw();
      setStatus("Paste your file first");
      config.focus();
      return;
    }
    result = window.McpConfigValidator.check(config.value);
    showAll = false;
    draw();
    const hasProblems = result.findings.length > 0;
    setStatus((isExample ? "Example file: " : "") + summary(), hasProblems ? "" : "ok");
  }

  // An old result must never stay beside text it was not made for.
  function textChanged(wasChecked) {
    clearTimeout(timer);
    result = null;
    draw();
    setStatus(!config.value ? "" : checkedOnce ? "Changed since the last check" : "Not checked yet");
    // On a narrow screen a new check replaces the editor, so wait for the button there.
    if (wasChecked && config.value.trim() && !narrow.matches) timer = setTimeout(check, RECHECK_DELAY);
  }

  let checkedOnce = false;

  // Buttons that replace the text keep the old one, because the browser's own undo loses it.
  function replaceText(text, { example = false } = {}) {
    const previous = config.value;
    undoText = previous !== text && previous.trim() && !isExample ? previous : null;
    config.value = text;
    isExample = example;
    undoButton.hidden = undoText === null;
  }

  config.addEventListener("input", () => {
    isExample = false;
    undoText = null;
    undoButton.hidden = true;
    textChanged(checkedOnce);
  });
  // The first click into the example selects it, so pasting replaces it.
  config.addEventListener("focus", () => {
    if (isExample && config.selectionStart === config.selectionEnd) {
      setTimeout(() => { if (isExample && config.selectionStart === config.selectionEnd) config.select(); }, 0);
    }
  });
  config.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      checkedOnce = true;
      check();
    }
  });

  checkButton.addEventListener("click", () => {
    if (!review.hidden) {
      showEditor();
      config.focus();
      return;
    }
    checkedOnce = true;
    check();
  });
  byId("example").addEventListener("click", () => {
    replaceText(EXAMPLE, { example: true });
    check();
  });
  byId("clear").addEventListener("click", () => {
    replaceText("");
    textChanged(false);
    config.focus();
  });
  byId("format").addEventListener("click", () => {
    if (!config.value.trim()) {
      check();
      return;
    }
    const found = window.McpConfigValidator.check(config.value).findings;
    // Formatting keeps only the last of two equal names, so it waits until that is fixed.
    if (found.some((finding) => finding.code === "invalid_json" || finding.code === "duplicate_key")) {
      check();
      setStatus("Fix the marked line before formatting");
      return;
    }
    const example = isExample;
    replaceText(formatJson(config.value), { example });
    check();
  });
  undoButton.addEventListener("click", () => {
    config.value = undoText;
    undoText = null;
    undoButton.hidden = true;
    isExample = false;
    check();
  });

  // Only moves whitespace, so long numbers and escapes stay exactly as written.
  function formatJson(text) {
    const tokens = text.replace(/^\ufeff/, "").match(/"(?:[^"\\]|\\.)*"|[{}[\],:]|[^\s{}[\],:"]+/g);
    let depth = 0;
    let out = "";
    const newLine = () => `\n${"  ".repeat(depth)}`;
    tokens.forEach((token, index) => {
      const next = tokens[index + 1];
      const before = tokens[index - 1];
      if (token === "{" || token === "[") {
        depth += 1;
        out += token;
        if (next !== "}" && next !== "]") out += newLine();
      } else if (token === "}" || token === "]") {
        depth -= 1;
        out += before === "{" || before === "[" ? token : newLine() + token;
      } else if (token === ",") out += token + newLine();
      else if (token === ":") out += ": ";
      else out += token;
    });
    return out;
  }

  for (const button of document.querySelectorAll("[data-copy]")) {
    const code = button.previousElementSibling;
    button.setAttribute("aria-label", `Copy: ${code.textContent}`);
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = "Copied";
      } catch {
        window.getSelection().selectAllChildren(code);
        button.textContent = "Press Ctrl+C";
      }
      setTimeout(() => { button.textContent = "Copy"; }, 2000);
    });
  }

  narrow.addEventListener("change", draw);
  // Line heights and note heights change when the fonts arrive.
  document.fonts.ready.then(() => { if (review.hidden) draw(); });

  // Firefox keeps typed text after a reload; never replace it with the example.
  if (config.value.trim()) {
    check();
  } else {
    replaceText(EXAMPLE, { example: true });
    check();
  }
})();
