// Run once while the image is built, after `gentle-ai install` (ADR-0069):
// merges the opencode.json of this folder into the one gentle-ai wrote, and
// appends smith's AGENTS.md to gentle-ai's global rules.
//
// Fails the build when an agent gentle-ai wrote has no model here, or this
// file names an agent gentle-ai did not write: a gentle-ai update that adds or
// renames an agent needs a model chosen for it, never a silent default.
//
// Usage: node configure.mjs <folder with opencode.json and AGENTS.md>

import { appendFileSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const source = process.argv[2];
const config = join(homedir(), ".config", "opencode");
const target = join(config, "opencode.json");

const installed = JSON.parse(readFileSync(target, "utf8"));
const smith = JSON.parse(readFileSync(join(source, "opencode.json"), "utf8"));

const written = Object.keys(installed.agent ?? {}).sort();
const chosen = Object.keys(smith.agent ?? {}).sort();
const unchosen = written.filter((name) => !chosen.includes(name));
const unknown = chosen.filter((name) => !written.includes(name));
if (unchosen.length || unknown.length) {
  console.error(
    `configure.mjs: agents of gentle-ai without a model in opencode.json: ${unchosen.join(", ") || "none"}; ` +
      `agents in opencode.json that gentle-ai did not write: ${unknown.join(", ") || "none"}`,
  );
  process.exit(1);
}

const { agent, mcp, ...settings } = smith;
const merged = { ...installed, ...settings, mcp: { ...installed.mcp, ...mcp }, agent: {} };
for (const name of written) {
  merged.agent[name] = { ...installed.agent[name], ...agent[name] };
}
writeFileSync(target, `${JSON.stringify(merged, null, 2)}\n`);

appendFileSync(join(config, "AGENTS.md"), `\n${readFileSync(join(source, "AGENTS.md"), "utf8")}`);
console.log(`configure.mjs: ${written.length} agents with their models`);
