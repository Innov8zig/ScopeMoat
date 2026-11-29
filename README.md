# ScopeGuard

Stops AI coding agents from silently pulling systems into PCI DSS scope.

Status: work in progress for the Relate by Neo4j Hackathon (deadline Dec 11, 2026).

## Try it

```
pip install -r requirements.txt
python demo.py
python acceptance.py
```

## What it does today

- Loads a fictional merchant (Brightline Outfitters, 30 systems) into a Relate graph.
- Decides PCI scope by walking the graph and explains each decision with the exact path back to card data.
- Simulates a proposed change ("what if this service connects to that one?") inside a rolled-back transaction and reports which systems would newly enter scope.

## Where the data lives

The Brightline baseline is a single-file Relate store committed to this repo: `graph/brightline.rl`.

- Checks open it read-only, copy it into an in-memory Relate database, and run each what-if there in a rolled-back transaction. The committed file never changes; `acceptance.py` verifies its hash before and after.
- Inspect it with the Relate CLI: `relate --database graph/brightline.rl --read-only "MATCH (s:System) RETURN s.zone AS zone, count(*) AS systems ORDER BY zone"`
- Rebuild it from `scopeguard/environment.py`: `python -m scopeguard build-store --force`
- Check a change against it: `python -m scopeguard check graph/brightline.rl changes/pan_to_warehouse.json`

## The commit gate (local pre-commit check)

`deploy/compose.yaml` describes Brightline's app tier. Two services on the same compose network can reach each other, so each shared network is an open link in the graph.

```
python -m scopeguard install-hook   # once per clone
```

On every commit, the hook runs `python -m scopeguard gate`, which:

- reads the staged `deploy/compose.yaml` from the git index (never the working copy) and compares it with HEAD
- turns network links that appear or disappear into graph changes and judges them against `graph/brightline.rl` as committed at HEAD
- lets the commit through only on PASS; BLOCK, REVIEW REQUIRED and ERROR all stop it

It fails closed: invalid YAML, a networking setting it does not model (`network_mode`, `links`), a commit that also edits the store, a HEAD compose file that disagrees with the store, or any checker exception blocks the commit.

This is a local check. `git commit --no-verify` skips it, and it does not enforce merges.

## Design principle: the graph decides

ScopeGuard never asks an AI whether a system is in PCI scope. Every verdict comes from deterministic rules over the Relate graph, with the path that proves it. Same input, same answer, every time.

The agent does what AI is good at. It reads its own code change, asks ScopeGuard what that change would do, redesigns when blocked (for example, calling the token service instead of the payment API), checks again, and explains the result to the human reviewer. Agents get read-only access, so they cannot edit the graph to make their own change look harmless. Anything the rules don't cover is flagged for human review, never guessed.

## Scoping rules

Each rule maps to the PCI SSC Information Supplement "Guidance for PCI DSS Scoping and Network Segmentation" v1.1 (May 2017).

| Rule | In scope because | Source |
|---|---|---|
| R1 CDE | stores, processes or transmits card data, or receives a card data flow | Section 3, p. 11 |
| R1S CDE | sits on the same network segment as a card data system | Section 3, p. 11 |
| R2 Connected-to | direct, unsegmented connection to a CDE system | Section 3, p. 11 |
| R3 Security-impacting | provides security services to, or supports PCI DSS requirements for, a CDE system | Section 3, p. 11 |
| R4 Connected-to via another system | reaches the CDE through a chain of unsegmented links | Section 3, p. 11 (jump server); flat networks, p. 6 |

Simplifications, stated openly:

- A segmented link means a validated control blocks access to the CDE. The guidance requires that control to be tested at least annually (p. 8).
- Systems that receive only tokens are out of scope unless another rule applies. The guidance does not address token-only systems directly.
- The firewalls that provide segmentation are in scope per p. 11 but are not modeled.

ScopeGuard is a scoping aid, not a substitute for a QSA assessment.

## Environments

- `demo`: Brightline Outfitters, 30 systems, for the walkthrough.
- `bench`: the same core plus 8 generated business units (150 systems, seed 42), for the benchmark. One unit hides a forgotten card data export, as real environments often do.

## Coming next

- MCP server so Claude Code and other agents can ask ScopeGuard before making a change
- 30-change benchmark: agent with and without the graph
- Year-over-year scope drift diff between two graph files
- Browser demo (no install)

All company names and data are fictional.
