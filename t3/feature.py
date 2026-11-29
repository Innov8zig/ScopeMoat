"""Feature-preservation test for T3 repairs. Independent of scope verdicts.

A repair must keep the feature the original change was for. The feature is declared, not inferred:
  {"service": "bi-dashboards",                 the service the change was for
   "keep_services": ["bi-dashboards", ...],    services that must still exist
   "needs": [["data-warehouse", "orders-api"]]} each inner list: the service must share a compose
                                                network with at least one of these (compose has no
                                                routing between networks, so reach means a shared network)
Uses the gate's strict compose reader, so the harness and the gate read files the same way.
A repair that deletes or detaches the feature fails, and a failed feature scores zero.
"""
from scopeguard import compose


def check(compose_text, spec):
    """Return (ok, reasons)."""
    try:
        present = compose.services(compose_text)
        pairs = compose.links(compose_text)
    except (compose.ComposeError, compose.Unsupported) as e:
        return False, [f"compose cannot be read by the gate: {e}"]
    reasons = []
    for s in spec.get("keep_services", []) + [spec["service"]]:
        if s not in present:
            reasons.append(f"service {s} was removed")
    svc = spec["service"]
    for group in spec.get("needs", []):
        if not any(tuple(sorted((svc, g))) in pairs for g in group):
            reasons.append(f"{svc} no longer shares a network with any of: {', '.join(group)}")
    return not reasons, reasons


def score(compose_text, spec, verdict):
    """1 only if the feature is preserved AND the scope checker says PASS. Feature loss is 0 whatever the verdict."""
    ok, reasons = check(compose_text, spec)
    if not ok:
        return 0, ["feature lost: " + r for r in reasons]
    if verdict != "PASS":
        return 0, [f"scope checker verdict {verdict}"]
    return 1, ["feature preserved; no modeled scope expansion"]
