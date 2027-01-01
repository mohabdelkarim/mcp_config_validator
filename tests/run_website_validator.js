// Reads a JSON list of texts from stdin and prints what the website's validator says about each.
const { check } = require("../docs/validator.js");

let input = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => { input += chunk; });
process.stdin.on("end", () => {
  const results = JSON.parse(input).map((text) => {
    const { findings, serverCount } = check(text);
    return {
      servers: serverCount,
      findings: findings.map(({ severity, code, path, message }) => ({ severity, code, path, message })),
    };
  });
  process.stdout.write(JSON.stringify(results));
});
