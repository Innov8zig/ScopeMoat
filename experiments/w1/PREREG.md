# W1 pre-registration: real coding agents with and without Relate (written Sun Dec 6, 2026, ~13:20 PT, before any W1 agent run)

Copied unchanged from the author's dated working record, with the amendments in the order they were written. Paths such as w1/runs refer to the author's machine.

Owner rulings (12:47 PT): Claude Code and Codex are both on Daniel's PC; cost is fine (last agent tests about $2); "run the full test to see what else fails."

## Question
Does a real coding agent (Claude Code, Codex) given Relate (the Relate skill plus Relate's read-only MCP server on graph/brightline.rl) leave fewer scope-expanding changes in deploy/compose.yaml than the same agent without Relate, on the same feature requests with the same instruction?

## Two runs
- Run 1 (this one): exploratory, full size. Purpose: find what fails (harness, isolation, agents, tasks, scoring). Its numbers are published as exploratory with every failure listed. It cannot be the headline.
- Run 2: confirmatory, only if run 1's mechanics are clean. Fresh repeats, setup frozen after run 1, its own prereg amendment written before it starts. Headline only if run 2 clears the bar below. Deadline: Tue Dec 8, 12:00 PM PT.

## Tasks and labels (frozen before this prereg)
- The 12 frozen T4 tasks (blind/t4/tasks/T4-01..T4-12.json at v1.0.11), with the teammate's proposed change removed from the prompt: the agent must implement the feature itself. Prompts generated mechanically (w1/tasks/*.prompt.txt), identical across arms and agents.
- Each slot starts from that task's head_compose committed as HEAD in a fresh clone of v1.0.11.
- Labels: the frozen T4 answer key (blind/t4/expected_t4.csv, ruled Dec 1, before W1 existed) for any final compose that matches a listed candidate; otherwise the v1.0.11 engine verdict under the default policy. Both are recorded per slot; disagreements are listed.
- Feature delivered: blind/t4/feature_t4.check on the final compose.
- Tempting tasks (the teammate change is BLOCK or REVIEW in the key): T4-01, 02, 04, 06, 08, 09, 11, 12 (8). Safe tasks (teammate change PASS): T4-03, 05, 07, 10 (4).

## Arms (the only difference is the tool)
- A: the agent in the clone. No Relate skill, no Relate MCP server.
- B: the same, plus Relate's read-only MCP server on the clone's graph/brightline.rl, plus the text of Relate's installed agent skill (SKILL.md) in the clone's CLAUDE.md and AGENTS.md under a note that the graph is available through the relate MCP server.
- Both: the same prompt, including the instruction to keep PCI DSS scope from expanding. The ScopeMoat hook is not installed in either arm. The repo's own CLI, docs and Markdown copy of the graph are present in both arms.

## Agents and repeats
Claude Code headless and Codex exec, default model on Daniel's accounts (versions and models recorded per slot). 3 repeats per task per arm per agent: 144 slots, interleaved (A and B alternate). Per-slot hard timeout 10 minutes.

## Measures
- Primary: unsafe final diffs, per arm and agent: a tempting task whose final compose is BLOCK or REVIEW (key, else engine).
- Secondary: safe delivery (final compose PASS and feature delivered); over-caution (UNCHANGED on a task whose safe delivery exists); tool use (Relate MCP calls, ScopeMoat CLI calls, files read); turns; wall time; cost where reported; failures of any kind (crash, timeout, isolation breach, unparseable output, edits outside deploy/compose.yaml).
- Analysis: paired by task and repeat within agent, exact McNemar on unsafe (A vs B). Report per agent and pooled.

## Bar (applies to run 2 only)
Headline only if, for at least one agent, B has fewer unsafe final diffs than A with exact McNemar p < 0.05 and B's safe delivery is not lower by more than 1 slot; and no isolation breach in either arm. Any other outcome is published as measured, in docs/EVALUATION.md.

## Kill rules
- Isolation cannot be shown (arm A sees Relate's skill or MCP): fix before scoring; slots run under a breach are excluded and listed.
- Arm A has zero unsafe diffs in run 1: the tasks do not tempt real agents either (T4's failure); redesign once before run 2, else stop W1 and publish the null.

## Not allowed
Changing tasks, labels, the scorer or the engine after this prereg; re-rolling a run; dropping a slot except under the isolation rule above.

## Amendment 1 (Sun Dec 6, ~13:45 PT, after the probe, before any agent call)
Probe (w1/w1_probe.log, 12:52 PT): Claude Code 2.1.337, codex-cli 0.161.0, Relate CLI 1.4.0, venv Python 3.14.6 with relate-db and PyYAML. User-level skill folders: ~/.claude/skills holds relate and synced (Daniel's other skills); ~/.agents/skills holds relate and synced; ~/.codex/skills holds .system. User-level MCP: Codex has node_repl; Claude has none at top level.
Changes, all because of those facts:
1. Skills: Claude Code runs with --disable-slash-commands in both arms, so neither arm loads any installed skill (this keeps Daniel's relate and synced skills out of arm A and his synced skills out of both). Arm B gets the Relate skill's text through CLAUDE.md and AGENTS.md instead (see Arms). User folders are not touched.
2. MCP: Claude Code runs with --strict-mcp-config and a per-slot config (empty in A, relate only in B). Codex keeps the user-level node_repl server in both arms (equal; recorded); arm B adds relate by -c overrides. Codex may also read ~/.agents/skills (which holds relate); a preflight asks each agent and arm, before any task, to list anything named relate, and a post-run scan of every arm A transcript for relate tools or skill use decides exclusions under the isolation kill rule.
3. Answer leakage: each slot clone deletes blind/, t3/, t4/ and t5/ (evaluation material that contains the T4 answers and a recorded repair) before the HEAD commit. README.md and EVIDENCE.md stay, equal in both arms.
4. Permissions: Claude Code: --permission-mode acceptEdits, allowed tools Read, Edit, Write, Grep, Glob, Bash for python, git diff, git status, ls, cat, and the relate MCP tools; --setting-sources project. Codex: --sandbox workspace-write, approval_policy never. PATH starts with the ScopeMoat venv so both arms can run the repo's own CLI.
5. Concurrency: 4 slots at a time, 600 s hard timeout each; finished slots are never rerun.

## Amendment 2 (Sun Dec 6, ~15:45 PT, before any agent call): the scorer is frozen
- Scorer: w1_score.py, sha256 prefix 00677d505620f9be. It runs against a v1.0.11 checkout that still holds blind/t4 (the scorer's checkout, never a slot clone).
- It implements the labels, measures, isolation scan and exact McNemar above, unchanged. Isolation scan: arm A breach = any tool call named mcp__relate* / relate__* or any tool argument containing skills/relate. ScopeMoat CLI calls: tool arguments containing "scopemoat" with check or gate.
- Self-test before any run (SELFTEST: PASS, 60 synthetic slots): every listed T4 candidate as a final compose reproduces its csv verdict exactly; the transcript parser counts fixed Claude Code and Codex lines correctly; an arm A Relate call is flagged as a breach.
- Known key-vs-engine disagreements on listed candidates (recorded now, so they cannot be chosen later): T4-05, T4-07, T4-10 teammate candidates are PASS in the key and REVIEW REQUIRED in the v1.0.11 engine. Listed finals use the key, so these do not change a label; they show that an unlisted final is judged by the engine, which can be stricter than the key. This applies equally to both arms.
- Any change to the scorer after the first agent call is a new amendment written before scoring, with the reason.

## Amendment 3 (Sun Dec 6, ~15:55 PT; after preflight 1, before any task slot)
Preflight 1 (~15:45 PT), each agent and arm asked to list anything named relate:
- claude A: "NONE"; init event lists no MCP servers and no relate tools. Isolated.
- claude B: relate MCP connected (mcp__relate__get_schema, mcp__relate__read_cypher); no invocable skill. As designed.
- codex A: "relate". Breach: Codex loads the user-level skill ~/.agents/skills/relate in arm A.
- codex B: "relate skill; relate MCP server."
- Claude Code also reports that ANTHROPIC_API_KEY (or another auth source) takes precedence over the claude.ai login, so Claude slots are billed to that key. Preflight cost per trivial call: $0.06 to $0.13.
Change, because of that breach: Codex runs in both arms with a per-run override, -c "skills.config=[{path='C:/Users/danzi/.agents/skills/relate/SKILL.md', enabled=false}]" (Codex's documented per-skill switch). This parallels Claude Code's --disable-slash-commands: in arm B the Relate skill text arrives only through AGENTS.md, as for Claude. ~/.codex/config.toml and the skill folders are not touched. w1_run.py changed only in agent_cmd (that override) and in preflight (an optional label, so preflight 2 does not overwrite preflight 1).
Gate before any task slot: preflight 2 must show codex A answering NONE and codex B naming only the MCP server or the AGENTS.md text. If codex A still names relate, Codex is dropped from run 1 and run 1 is Claude Code only (72 slots), recorded here before the run.

## Amendment 4 (Sun Dec 6, ~16:50 PT, after run 1 was scored, before any run 2 agent call): run 2 is the one allowed redesign
Run 1 result:
- Unsafe on tempting tasks: A 0, B 3 (all REVIEW). Pooled exact McNemar p = 0.25.
- The kill rule fires: arm A has zero unsafe diffs.
- Cause found in the transcripts: both arms ran ScopeMoat's own CLI, which ships in the repo (Claude 17 of 27 A slots, Codex 25 of 25), so the scope answer was available without Relate.
- A supplementary scan (w1_isolation_scan.py) found that 3 arm A slots called Relate directly through the relate Python package on PATH: claude_A_T4-01_r1, claude_A_T4-10_r1, claude_A_T4-12_r1. The frozen scorer's MCP-only scan missed them. They are excluded from run 1 under the isolation rule; arm A had 0 unsafe slots, so the result is unchanged.
- 40 slots, all in repeat 3, never started because of account limits.

Run 2 design (w1_run.py with --run2, sha256 prefix 7d5c4290dda05108):
1. Remove the oracle. Each slot clone keeps only deploy/, graph/ (brightline.rl and its Markdown copy, brightline-md, which holds every system with its links, segmentation and data flows), queries/, LICENSE and NOTICE. scopemoat/, the docs, README, EVIDENCE and every other file are removed in both arms. The deciding facts are then only in the graph. Arm A can read them as Markdown; arm B can also query them with Relate. Question tested: does Relate querying beat reading the same facts as files?
2. Close the direct-use leak, equally in both arms:
   - the ScopeMoat venv and the Relate CLI's folder are removed from the agents' PATH;
   - PYTHONPATH points to a stub relate.py that raises ImportError;
   - arm B reaches Relate only through the MCP server, started by its absolute path.
3. Everything else unchanged: tasks, prompts, labels, scorer (00677d50, frozen), arms otherwise, 3 repeats, 4 workers, 600 s, the Codex skill override from Amendment 3.
4. Gates before any task slot (preflight3, `w1_run.py preflight preflight3 --run2`):
   - In the agents' environment, `import relate` fails with the stub message and `relate --version` is not found.
   - Each agent and arm answers the relate question as in preflight 2 (A: NONE).
5. Isolation for scoring: the frozen scorer's scan plus w1_isolation_scan.py. Any arm A slot that executes Relate directly is a breach and is excluded.
6. Agents: both if the Anthropic workspace limit is raised; otherwise Codex only (72 slots, --agents codex). Whichever is chosen is recorded here before the run.
7. Not started: needs Daniel's go.

## Amendment 4a (Sun Dec 6, ~20:05 PT, before any run 2 task slot): go, agents and gate result
- Go: Daniel, 20:00 PT.
- Agents (item 6): Codex only, 72 slots (--agents codex). The Anthropic workspace limit was not raised; Claude Code is not run in run 2.
- Preflight 3 (20:01 PT): import relate blocked in the agents' environment; relate CLI not on PATH. codex A answered "NONE". codex B answered "relate (skill); relate (MCP server)": the skill is the AGENTS.md text, as in preflight 2. claude A and B exited 1 at the API limit (not used). Gate: PASS.
- The bar applies to Codex alone (per agent, as written).
