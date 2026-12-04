# Provider reference: how the run is scored

Written and committed before any engine run on these cases. `provider_reference/run.py` implements exactly this.
Nothing here changes after the run.

## 1. Scored label set

- Start from `labels.json` (27 labels).
- Remove the IDs that `labels_addendum.json` lists as `withdrawn`: A3-02 and A3-03.
- Add the ID it lists as `added`: A3-05.
- That gives **26 scored labels**, which equals `labels_addendum.json` `scored_total`. `run.py` stops before the
  engine runs if the count, the IDs or the table below disagree with the frozen files.

## 2. Label ID -> graph node

| Label | Case | Publisher label | Graph node |
|---|---|---|---|
| A1-01 | A1 | CDE | PCI-Workload-Prod-Account |
| A1-02 | A1 | OTHER | Management-Account (NOT MODELABLE, section 5) |
| A1-03 | A1 | OTHER | Security-Tooling-Prod-Account |
| A1-04 | A1 | OTHER | Log-Archive-Prod-Account |
| A1-05 | A1 | OTHER | Shared-Services-Prod-Account |
| A1-06 | A1 | OTHER | Network-Prod-Account |
| A1-07 | A1 | OUT | Non-PCI-Workload-Prod-Account |
| A1-08 | A1 | OUT | PCI-Workload-Test-Account |
| A1-09 | A1 | OUT | Non-PCI-Workload-Test-Account |
| A1-10 | A1 | OUT | Security-Tooling-Test-Account |
| A1-11 | A1 | OUT | Shared-Services-Test-Account |
| A1-12 | A1 | OUT | Network-Test-Account |
| A1-13 | A1 | OUT | Other-Accounts |
| A2-01 | A2 | CDE | cde-account |
| A2-02 | A2 | OTHER | connected-account |
| A2-03 | A2 | OUT | out-of-scope-account |
| A3-01 | A3 | OTHER | api-gateway |
| A3-05 | A3 | OUT | non-cde-resource-via-api-gateway |
| G1-01 | G1 | CDE | checkout-app |
| G1-02 | G1 | CDE | tokenization-service |
| G1-03 | G1 | OUT | main-web-app |
| G1-04 | G1 | OUT | cart-db |
| G1-05 | G1 | OUT | session-store |
| G1-06 | G1 | OUT | main-app-db |
| G2-01 | G2 | OTHER | transaction-processing-project = pubsub, dataflow, fulfillment-service, inventory-db, transaction-db, looker |
| G2-02 | G2 | OUT | webapp-project = ecommerce-webapp, ecommerce-db |

The G2 project members are the `groups_for_reporting_only` lists in `graphs/G2.json`, and `run.py` checks them
against that file. cde-project and cloud-dlp are in neither project. Structure nodes (internet, user,
card-processor, logging, dns, ntp, cde-project, cde-vpc-resources, cloud-dlp) carry no label. Their engine output
is reported in a separate table and is not scored.

## 3. Project rule (G2-01, G2-02), declared before the run

**Project = the most in-scope member result.**

1. If any member is CDE, the project is CDE.
2. Otherwise, if any member is OTHER, the project is OTHER.
3. Otherwise, if any member returned a value other than CDE, OTHER or OUT (UNRESOLVED, a missing node or an error),
   the project takes that value. It is reported as another result and counts as not matched.
4. Otherwise, every member is OUT, and the project is OUT.

The same rule applies to G2-01 (6 members) and G2-02 (2 members). Every member's result, rule and basis is listed
in the project row.

## 4. Engine output -> label

The engine is called the way both SSC reference runs called it (`origin/ssc-reference-examples`,
`experiments/ssc_examples/run.py` and `experiments/ssc_2024/run.py`):

- Each graph is written to a throwaway Relate store (`rules_v5.build_store_from_spec`).
- The **Python rules** classify every system: `rules_v5.classes(Model)`. The system is CDE or OTHER if it is in the
  best-case scope (missing evidence treated as blocked); the CDE rules R1, R1S and R2 give CDE and any other rule
  gives OTHER. Otherwise it is UNRESOLVED if it is in the worst-case scope only (missing evidence treated as open).
  Otherwise it is OUT.
- The **Relate provider** classifies again, with R4/R4R membership answered by Cypher (`reach.Provider`). That is the
  SSC runs' `classes_relate`.

Scoring uses the **Python classification**, as both SSC runs did. The Relate provider's value appears in its own
column. Any disagreement between the two is reported and left unresolved; neither value is chosen afterwards.

Mapping, the same as the SSC runs:

| Engine value | Scored as |
|---|---|
| CDE | CDE |
| OTHER | OTHER |
| OUT | OUT |
| UNRESOLVED, missing node, ERROR, anything else | **another result**: own column, not matched, never mapped to a label |

## 5. A1-02 Management-Account: NOT MODELABLE

`labels.json` says to score A1-02 "not modelable" if there is no admin-plane edge type. GAPS.md A1-NE1 confirms there
is none: the node is kept with no edge. A1-02 is reported as **NOT MODELABLE**, with the engine's output shown next to
it, and it is **excluded from the match denominator**.

**Headline denominator = 25** (26 scored labels minus A1-02).

## 6. Per-label outcome

Each label row has these columns:

- label ID;
- system;
- publisher label;
- engine label (Python);
- Relate provider label;
- outcome;
- rule(s) that fired;
- the engine's basis text.

Outcome is one of:

- **match**: the engine label equals the publisher label.
- **stricter**: the engine places the system further into scope than the publisher did: OUT -> OTHER, OUT -> CDE or
  OTHER -> CDE.
- **looser**: the reverse: CDE -> OTHER, CDE -> OUT or OTHER -> OUT.
- **other**: the engine value is not CDE, OTHER or OUT (section 4).
- **not modelable**: A1-02 only (section 5).

Where the rule and basis come from:

- Rule: the best-case finding's rule (R1, R1S, R2, R2C, R3, R3U, R4, R4R).
- Basis: that finding's `reason()` text.
- An UNRESOLVED result is reported in these words, here and in `RESULTS.md`, unchanged: **"ScopeMoat withheld OUT:
  in scope only if missing evidence is treated as open (fails closed)"**. Its rule column shows "none (worst case:
  <rule>)", and the basis is that sentence followed by the worst-case finding's basis.
- An OUT system shows "none".

Every rule is mapped to its PCI SSC criterion in `RULE_TO_SSC.md`.

Headline: "Against 25 modelable scope labels published by AWS and Google Cloud (26 scored; A1-02 not modelable),
ScopeMoat matched X. In Y places it was stricter than the provider; in Z places it was looser; W returned another
result." X + Y + Z + W = 25.

## 7. Order, raw output and variants

1. The run covers the 5 PRIMARY graphs (A1, A2, A3, G1, G2), then the 5 variants in `VARIANTS.md` table order:
   - A3_r5_gw_noncde
   - A3_r5_cde_gw
   - A3_r5_both
   - A1_gval_restricted
   - G1_gval_restricted
2. The run uses the repository's `.venv` interpreter (`.venv\Scripts\python.exe`), the one the commit gate and the
   SSC runs used. `run.py` refuses to run under any other interpreter. Before the engine runs, a preflight is taken
   and printed. It holds:
   - the git HEAD;
   - `sys.executable`;
   - the Python version (`sys.version`);
   - the relate package version (`relate.__version__`, else `importlib.metadata.version("relate")`);
   - the `relate --version` CLI output, or "not on PATH";
   - the output of `<venv python> -m pip freeze`, kept in memory as a string;
   - the sha256 of the engine files (engine, rules_v5, reach, store) and of all 10 graphs;
   - the scored label count;
   - `"toy_engine_check": "ok"`.

   The preflight makes two checks. Each one raises on failure, and `run.py` then stops before `results/raw/` is
   created:
   - **Graphs match the freeze.** Each of the 10 graph files is hashed (sha256) and compared with the same file at
     `provider-ref-frozen-2026-12-04`, read with `git show <tag>:<path>` and hashed in memory. If any hash differs,
     the run is refused.
   - **Toy engine check.** A two-node toy spec is written to a temp folder. It has one system with
     `stores_pan: true`, one other system and one `missing` link, and it is not based on any provider graph.
     `engine_raw("_toy", toy_path)` is called exactly as the run calls it. The check confirms that
     `classes_python` and `classes_relate` both return a class for both nodes. The result is then discarded and the
     temp folders (spec and store) are deleted.

   When the run starts, before the first graph is classified, `results/raw/ENVIRONMENT.txt` is written. It holds
   `sys.executable`, the Python and relate versions, the `relate --version` output, the git HEAD and the pip freeze
   output. The rest of the preflight goes to `results/raw/_preflight.json`. `run.py --preflight` prints the same
   record, including both checks, without classifying any provider graph and without writing anything to the
   repository.
3. Raw engine output for each graph is written to `results/raw/<graph>.json` before anything is scored. A raw file
   holds:
   - the graph's sha256;
   - a reference to `ENVIRONMENT.txt` (not a copy of it), plus the git HEAD, the Python and relate versions, the
     `relate --version` output and the sha256 of the engine files;
   - both classifications;
   - every best-case and worst-case finding (rule, path, reason);
   - conflicts;
   - the hop policy.
4. If the engine errors on any graph, the error goes into that graph's raw file, the run stops, and nothing is
   scored. The graph and the engine are not changed.
5. Scoring reads only `results/raw/` and writes `results/scored.json` and `results/tables.md`.
6. **The headline comes from PRIMARY only.** Each variant gets one table listing only the systems whose engine label
   differs from PRIMARY. Columns:
   - system;
   - label (or "unscored");
   - publisher label;
   - PRIMARY engine label;
   - variant engine label;
   - the rule in the variant;
   - the outcome change.

   A variant is never substituted for PRIMARY or combined with another variant (`VARIANTS.md`).
7. `run.py` runs once. It refuses to run if `results/raw/` already exists. Results are reported as they come out.
   No run is repeated to get a different number, and no run is chosen over another.

## 8. Phase B cold count check (after scoring, before RESULTS.md)

After `run.py` has scored, a cold reviewer subagent recounts the headline. It has no access to `run.py`,
`scored.json`, `tables.md`, this file or the conversation.

It receives only:

- `results/raw/*.json`;
- `labels.json`;
- `labels_addendum.json`;
- `graphs/G2.json`, for the project membership in `groups_for_reporting_only` (approved by Daniel at A5).

It does not receive `run.py`, `SCORING.md` or `RULE_TO_SSC.md`.

It gets this one instruction, verbatim:

> Count, for the 25 labels other than A1-02, how many raw Python classes equal the label key, are further into scope
> (OUT<OTHER<CDE), are less far, or are any other value; for G2-01 and G2-02 use the most in-scope value among the
> members listed in G2.json groups_for_reporting_only.

Its four counts must equal the scorer's match, stricter, looser and other counts. If any count differs, `RESULTS.md`
reports both sets of counts and marks the run **disputed**. Neither count is chosen, and the run is not repeated.

## 9. Wording

Never "validated by AWS/Google", "compliant" or "QSA-grade". This is a scope model run on published provider
reference architectures, not a QSA assessment.
