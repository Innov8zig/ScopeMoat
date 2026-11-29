"""Read network attachments from a docker compose file.

Model: two services attached to the same compose network can reach each other,
so every pair of services sharing a network is an open link (CONNECTS_TO with
segmentation 'none'). A service with no `networks` key, or an empty list or
mapping, joins the `default` network, as compose does.

The gate accepts only a small, explicit subset of compose (an allowlist).
Anything else raises Unsupported, which the gate reports as REVIEW REQUIRED:
  - any service key outside ALLOWED_SERVICE_KEYS (for example ports,
    network_mode, links, extends, extra_hosts, dns, volumes, privileged,
    cap_add, devices, use_api_socket): these can change reachability or grant
    access to the host or the container engine
  - per-service network options (aliases, fixed addresses)
  - network definitions with any setting (external, name, driver, internal, ...)
  - top-level keys other than services, networks, name, version, volumes,
    configs, secrets and x- extensions (for example include)
A file that is not valid YAML or not a compose mapping raises ComposeError,
which the gate reports as ERROR.
"""
import itertools

import yaml

ALLOWED_SERVICE_KEYS = ("image", "build", "command", "entrypoint", "environment", "env_file",
                        "depends_on", "restart", "healthcheck", "labels", "working_dir",
                        "container_name", "networks")
ALLOWED_TOP_LEVEL = ("services", "networks", "name", "version", "volumes", "configs", "secrets")


class ComposeError(ValueError):
    """The file cannot be read as a compose file."""


class Unsupported(ValueError):
    """The file uses a setting the model does not cover."""


def _load(text):
    if not text.strip():
        return {"services": {}, "networks": {}}
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ComposeError(f"compose.yaml is not valid YAML: {e}") from None
    if not isinstance(doc, dict):
        raise ComposeError("compose.yaml must be a mapping")
    if doc.get("services") is None:
        doc["services"] = {}
    if not isinstance(doc["services"], dict):
        raise ComposeError("top-level services must be a mapping")
    for name, svc in doc["services"].items():
        if not isinstance(svc, dict):
            raise ComposeError(f"service '{name}' must be a mapping, not {type(svc).__name__}")
    for key in doc:
        if key not in ALLOWED_TOP_LEVEL and not str(key).startswith("x-"):
            raise Unsupported(f"top-level '{key}' is not modeled (only {', '.join(ALLOWED_TOP_LEVEL)})")
    nets = doc.get("networks")
    if nets is None:
        nets = doc["networks"] = {}
    if not isinstance(nets, dict):
        raise ComposeError("top-level networks must be a mapping")
    for net, spec in nets.items():
        if spec not in (None, {}):
            raise Unsupported(f"network '{net}' has settings ({', '.join(spec) if isinstance(spec, dict) else spec}); "
                              "only plain networks are modeled")
    return doc


def services(text):
    """Return the set of service names in compose text."""
    return {str(name) for name in (_load(text).get("services") or {})}


def memberships(text):
    """Return {network: set(services)} for compose text ('' means no file)."""
    doc = _load(text)
    declared = set(doc.get("networks") or {}) | {"default"}
    nets = {}
    for name, svc in doc["services"].items():
        for key in svc:
            if key not in ALLOWED_SERVICE_KEYS and not str(key).startswith("x-"):
                raise Unsupported(f"service '{name}' uses '{key}', which ScopeGuard does not model")
        attached = svc.get("networks")
        if attached in (None, [], {}):
            attached = ["default"]  # compose attaches services with no or empty networks to default
        if isinstance(attached, dict):
            for net, opts in attached.items():
                if opts not in (None, {}):
                    raise Unsupported(f"service '{name}' sets options on network '{net}', which are not modeled")
            attached = list(attached)
        if not isinstance(attached, list) or not all(isinstance(n, str) for n in attached):
            raise ComposeError(f"service '{name}': networks must be a list or mapping of names")
        for net in attached:
            if net not in declared:
                raise ComposeError(f"service '{name}' uses undeclared network '{net}'")
            nets.setdefault(net, set()).add(str(name))
    return nets


def links(text):
    """Return {(a, b): sorted networks} for every pair of services sharing a network."""
    pairs = {}
    for net, members in memberships(text).items():
        for a, b in itertools.combinations(sorted(members), 2):
            pairs.setdefault((a, b), []).append(net)
    return {k: sorted(v) for k, v in pairs.items()}
