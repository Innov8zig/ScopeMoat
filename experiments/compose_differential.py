"""Differential test: does the gate read a Compose file the way Docker Compose does?

Generates random Compose files (anchors, merge keys, keys written over merged ones, nested and list merges,
YAML 1.1 words, quoted names, duplicate keys, Compose's !reset / !override tags), runs each through
`docker compose config` and through scopemoat.compose.memberships, and sorts every file into one bucket:
  agree            both read the file and give the same service-to-network memberships
  refused, both    the gate refuses it (ERROR or REVIEW) and Compose rejects it too
  refused, tag     the gate holds it for review because it uses !reset or !override; Compose accepts it
  refused, other   the gate refuses a file Compose accepts, for any other reason (stricter than Compose)
  looser           the gate reads a file Compose rejects
  danger           both read the file and the memberships differ (a possible false PASS)
PASS means: no danger, no looser and no "refused, other" file, so on this corpus the gate reads exactly what
Compose reads and refuses only what Compose rejects, plus the two tags. Settings outside the gate's supported
subset (ports, volumes, ...) are not generated; acceptance.py covers those (REVIEW REQUIRED).
Usage: python -m experiments.compose_differential [N] [SEED]   (needs the docker CLI with compose v2+)
"""
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from scopemoat import compose  # noqa: E402

WORDS = ["n0", "n1", "n2", "n3", "no", "on", "yes", "off", "y", "null", "0123", "1e3", "true", "\"1e3\"", "\"no\"", "\"0123\""]


def gen(rng):
    nets = rng.sample(["n0", "n1", "n2", "n3"] + rng.sample(WORDS[4:], 1), rng.randint(2, 4))
    svcs = [f"s{i}" for i in range(rng.randint(2, 4))]
    lines, anchors = [], []

    def netval(choices):
        pick = rng.sample(choices, rng.randint(1, min(2, len(choices))))
        if rng.random() < 0.5:
            return "[" + ", ".join(pick) + "]", None
        return None, ["      " + p + ":" + rng.choice(["", " {}", " null"]) for p in pick]

    for i in range(rng.randint(1, 3)):
        name = f"a{i}"
        lines.append(f"x-{name}: &{name}")
        if anchors and rng.random() < 0.3:
            lines.append(f"  <<: *{rng.choice(anchors)}")
        r = rng.random()
        if r < 0.7:
            flow, block = netval(nets)
            if flow:
                lines.append(f"  networks: {flow}")
            else:
                lines.append("  networks:")
                lines += [b[2:] for b in block]
        elif r < 0.85:
            lines.append(f"  image: img{i}")
        else:
            lines.append("  restart: always")
        anchors.append(name)
    lines.append("services:")
    for s in svcs:
        lines.append(f"  {s}:")
        body = [[f"    image: {s}"]]
        if rng.random() < 0.6:
            refs = rng.sample(anchors, rng.randint(1, len(anchors)))
            body.append(["    <<: " + (f"*{refs[0]}" if len(refs) == 1 and rng.random() < 0.6
                                        else "[" + ", ".join("*" + x for x in refs) + "]")])
        r = rng.random()
        if r < 0.45:
            flow, block = netval(nets)
            tag = rng.choice(["", "", "", " !override", " !reset"]) if rng.random() < 0.15 else ""
            if flow:
                body.append([f"    networks:{tag} {flow}"])
            else:
                body.append([f"    networks:{tag}"] + block)
        if rng.random() < 0.05:
            body.append([f"    networks: [{rng.choice(nets)}]"])  # possible duplicate key
        rng.shuffle(body)  # keys in any order; each key's lines stay together
        lines += [line for group in body for line in group]
    lines.append("networks:")
    for n in nets:
        lines.append(f"  {n}:")
    return "\n".join(lines) + "\n"


def docker_view(text, work):
    path = os.path.join(work, "compose.yaml")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    p = subprocess.run(["docker", "compose", "-p", "diff", "-f", path, "config", "--format", "json"],
                       capture_output=True, text=True, timeout=60)
    if p.returncode:
        return None, p.stderr.strip().splitlines()[-1] if p.stderr.strip() else "error"
    doc = json.loads(p.stdout)
    view = {}
    for s, spec in (doc.get("services") or {}).items():
        for n in (spec.get("networks") or {"default": None}):
            view.setdefault(str(n), set()).add(str(s))
    return view, None


def gate_view(text):
    try:
        return {str(k): v for k, v in compose.memberships(text).items()}, None
    except compose.Unsupported as e:
        return None, f"REVIEW: {e}"
    except compose.ComposeError as e:
        return None, f"ERROR: {str(e).splitlines()[0]}"


ORDER = ("agree", "refused, both", "refused, tag", "refused, other", "looser", "danger")


def classify(dv, gv, gerr):
    if gv is None:
        if dv is None:
            return "refused, both"
        return "refused, tag" if gerr.startswith("REVIEW: the Compose YAML tag !") else "refused, other"
    if dv is None:
        return "looser"
    return "agree" if dv == gv else "danger"


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 20261205
    rng = random.Random(seed)
    work = tempfile.mkdtemp(prefix="compose-diff-")
    ver = subprocess.run(["docker", "compose", "version", "--short"], capture_output=True, text=True).stdout.strip()
    counts, examples = {k: 0 for k in ORDER}, {}
    for _ in range(n):
        text = gen(rng)
        dv, derr = docker_view(text, work)
        gv, gerr = gate_view(text)
        kind = classify(dv, gv, gerr)
        counts[kind] += 1
        examples.setdefault(kind, []).append((text, dv, derr, gv, gerr))
    bad = counts["danger"] + counts["looser"] + counts["refused, other"]
    print(f"compose differential: {n} files, seed {seed}, Docker Compose {ver or 'unknown'}: "
          + ", ".join(f"{k} {counts[k]}" for k in ORDER))
    for kind in ("danger", "looser", "refused, other"):
        for text, dv, derr, gv, gerr in examples.get(kind, [])[:3]:
            print(f"--- {kind}\n{text}docker: {dv or derr}\ngate:   {gv or gerr}")
    print("PASS: the gate read every file Compose read, with the same memberships, and refused only files Compose "
          "rejects or that use !reset / !override" if not bad else f"FAIL: {bad} file(s) in danger, looser or "
          "refused, other")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
