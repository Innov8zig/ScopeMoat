# PCI SSC 2024 modern architectures examples (outside labels)

Source: PCI SSC Information Supplement, PCI DSS Scoping and Segmentation Guidance for Modern Network Architectures
(September 2024). Each expected result in `labels.json` cites its section, page and a short quote, and lists the
judgment calls the source leaves open. Labels committed (a92a99e) before the engine was run. Data only; the engine,
rules and answer key are unchanged. Kept separate from `experiments/w3_gke` (Google) and `experiments/ssc_examples`
(SSC 2017).

Run: `python -m experiments.ssc_2024.run`

## Result (first run): 15 of 15 scored labels matched; Python and the Relate provider agree on every system
| Example (section, page) | Systems scored | Matched |
|---|---|---|
| E1 Proxy pattern (9.2.1, pp. 30-31) | cde-app CDE, proxy OTHER, non-cde-app OUT | 3/3 |
| E2 Managed proxy (9.2.2, pp. 31-32) | cde-app CDE, managed-proxy OTHER, pci-shared OTHER, descoped-app OUT | 4/4 |
| E3 Serverless (p. 6) | cde-app CDE, function OTHER | 2/2 |
| E4 Intermediate managed service (9.2.4, p. 33) | bucket CDE | 1/1 |
| E5 Service-mesh authorization (9.2.6, p. 39) | pci-workload CDE, prod-uptime OTHER | 2/2 |
| E6 CI/CD (7.1, p. 24) | cde-app CDE, pipeline OTHER, code-repo OTHER | 3/3 |

## Read this before quoting the number
- 6 of the 15 are CDE labels on systems modeled as holding account data; they test little. The informative ones are the
  9 non-CDE labels (7 OTHER, 2 OUT).
- The 2 OUT results depend on a mapping choice: a proxy that terminates connections is recorded as not forwarding
  traffic into the CDE. The SSC's condition (no account data through the proxy, verified) is modeled as met.
- Most examples are one hop. code-repo (E6) is the only two-hop case: it reaches the CDE only through the pipeline.
- Judgment calls, not scored: E4 reader-app (the SSC says clients are unaffected only if verified, and that the
  service should be assessed regardless of function; ScopeMoat says OTHER). Not modeled: 9.2.3 API gateway, 4.1 zero
  trust, 3.1.1 multi-cloud subnets, 9.2.5 native mesh (no classification stated in the text read).
- Source access: the official link (PCI SSC blog, 9 Sep 2024) did not load in Claude's environment; the text was read
  from a third-party copy. Page numbers must be checked against the official copy before publishing. Checked so far: E1 (pp. 30-31), E2 (pp. 31-32), E3 (p. 6), E4 (p. 33) and E6 (p. 24); E5's cited page (39) is wrong, correction pending; statements and pages match the official copy.

Scope model on the PCI SSC's illustrative examples; not a QSA assessment.
