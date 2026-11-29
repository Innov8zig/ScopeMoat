"""Read network attachments from a docker compose file.

Model: two services attached to the same compose network can reach each other,
so every pair of services sharing a network is an open link (CONNECTS_TO with
segmentation 'none'). A service with no `networks` key joins the `default`
network, as compose does.

Settings that change networking in ways this model does not cover
(network_mode, links, external_links) raise Unsupported, which the gate
reports as REVIEW REQUIRED. A file that is not valid YAML or not a compose
mapping raises ComposeError, which the gate reports as ERROR.
"""
import itertools

import yaml

UNSUPPORTED_KEYS = ("network_mode", "links", "external_links")


class ComposeError(ValueError):
    """The file cannot be read as a compose file."""


class Unsupported(ValueError):
    """The file uses a networking setting the model does not cover."""


def memberships(text):
    """Return {network: set(services)} for compose text ('' means no file)."""
    if not text.strip():
        return {}
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ComposeError(f"compose.yaml is not valid YAML: {e}") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("services", {}), dict):
        raise ComposeError("compose.yaml must be a mapping with a 'services' mapping")
    nets = {}
    for name, svc in (doc.get("services") or {}).items():
        svc = svc or {}
        if not isinstance(svc, dict):
            raise ComposeError(f"service '{name}' must be a mapping")
        for key in UNSUPPORTED_KEYS:
            if key in svc:
                raise Unsupported(f"service '{name}' uses '{key}', which ScopeGuard does not model")
        attached = svc.get("networks", ["default"])
        if isinstance(attached, dict):
            attached = list(attached)
        if not isinstance(attached, list) or not all(isinstance(n, str) for n in attached):
            raise ComposeError(f"service '{name}': networks must be a list or mapping of names")
        for net in attached:
            nets.setdefault(net, set()).add(str(name))
    return nets


def links(text):
    """Return {(a, b): sorted networks} for every pair of services sharing a network."""
    pairs = {}
    for net, members in memberships(text).items():
        for a, b in itertools.combinations(sorted(members), 2):
            pairs.setdefault((a, b), []).append(net)
    return {k: sorted(v) for k, v in pairs.items()}


def diff_ops(head_text, staged_text):
    """Return (ops, notes): engine operations and a readable line for each."""
    head, staged = links(head_text), links(staged_text)
    ops, notes = [], []
    for a, b in sorted(set(head) - set(staged)):
        ops.append({"op": "remove", "rel": "CONNECTS_TO", "source": a, "target": b})
        notes.append(f"- {a} -- {b} (no longer share {', '.join(head[(a, b)])})")
    for a, b in sorted(set(staged) - set(head)):
        ops.append({"op": "add", "rel": "CONNECTS_TO", "source": a, "target": b, "segmentation": "none"})
        notes.append(f"+ {a} -- {b} (open, share {', '.join(staged[(a, b)])})")
    return ops, notes
