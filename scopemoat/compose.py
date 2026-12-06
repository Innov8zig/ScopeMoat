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
ALLOWED_BUILD_KEYS = ("context", "dockerfile", "args", "target", "labels")


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that refuses duplicate mapping keys (YAML would keep only the last). YAML merge keys
    (`<<: *anchor`) are expanded as Compose expands them: keys written in the mapping win over merged ones,
    and the merged result goes through the same allowlist as any other key."""


_MERGE_TAG = "tag:yaml.org,2002:merge"

# Read plain words the way Docker Compose does: only true/false are booleans. PyYAML follows YAML 1.1, where
# yes/no/on/off/y/n are booleans too, so a network named `no` would otherwise become False.
_BOOL_TAG = "tag:yaml.org,2002:bool"
_StrictLoader.yaml_implicit_resolvers = {
    first: [(tag, regexp) for tag, regexp in resolvers if tag != _BOOL_TAG]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()}
_StrictLoader.add_implicit_resolver(
    _BOOL_TAG, __import__("re").compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF"))


# Unquoted scalars Docker Compose (YAML 1.2) reads as numbers where PyYAML (YAML 1.1) keeps text, such as 1e3.
# Resolving them as floats here makes them non-string names, which Compose rejects too; quoted, they stay names.
_StrictLoader.add_implicit_resolver(
    "tag:yaml.org,2002:float",
    __import__("re").compile(r"^[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)[eE][-+]?[0-9]+$"), list("-+0123456789."))


def _name_ok(key):
    return isinstance(key, str)


def _compose_tag(loader, tag_suffix, node):
    raise Unsupported(f"the Compose YAML tag !{tag_suffix} (line {node.start_mark.line + 1}) is not modeled; "
                      "it changes how values merge across files")


_StrictLoader.add_multi_constructor("!", _compose_tag)


def _no_duplicates(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        if key_node.tag == _MERGE_TAG:
            continue  # expanded by SafeLoader.construct_mapping (flatten_mapping) below
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise ComposeError(f"duplicate key '{key}' at line {key_node.start_mark.line + 1}; "
                               "YAML would silently keep only the last value")
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicates)


class ComposeError(ValueError):
    """The file cannot be read as a compose file."""


class Unsupported(ValueError):
    """The file uses a setting the model does not cover."""


def _load(text):
    """Parse compose text. None means the file does not exist (no services);
    any present text, even empty, must be a valid compose mapping."""
    if text is None:
        return {"services": {}, "networks": {}}
    try:
        doc = yaml.load(text, Loader=_StrictLoader)  # noqa: S506 (SafeLoader subclass)
    except yaml.YAMLError as e:
        raise ComposeError(f"compose.yaml is not valid YAML: {e}") from None
    if not isinstance(doc, dict):
        raise ComposeError("compose.yaml must be a mapping (an empty file is not a compose file)")
    if not isinstance(doc.get("services"), dict):
        raise ComposeError("top-level services must be present and be a mapping")
    for section in ("services", "networks"):
        bad = [k for k in (doc.get(section) or {}) if not _name_ok(k)] if isinstance(doc.get(section), dict) else []
        if bad:
            raise ComposeError(f"non-string key in {section}: {bad[0]!r} (Docker Compose rejects it too; quote the name)")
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
    """Return the set of service names in compose text (None: no file)."""
    return {str(name) for name in (_load(text).get("services") or {})}


def memberships(text):
    """Return {network: set(services)} for compose text (None means no file)."""
    doc = _load(text)
    declared = set(doc.get("networks") or {}) | {"default"}
    nets = {}
    for name, svc in doc["services"].items():
        for key in svc:
            if key not in ALLOWED_SERVICE_KEYS and not str(key).startswith("x-"):
                raise Unsupported(f"service '{name}' uses '{key}', which ScopeMoat does not model")
        build = svc.get("build")
        if isinstance(build, dict):
            for key in build:
                if key not in ALLOWED_BUILD_KEYS:
                    raise Unsupported(f"service '{name}' sets build.{key}, which ScopeMoat does not model "
                                      "(build-time networking and privileges need review)")
        elif build is not None and not isinstance(build, str):
            raise ComposeError(f"service '{name}': build must be a path or a mapping")
        attached = svc.get("networks")
        if attached in (None, [], {}):
            attached = ["default"]  # compose attaches services with no or empty networks to default
        if isinstance(attached, dict):
            if not all(_name_ok(n) for n in attached):
                raise ComposeError(f"service '{name}': non-string network name (quote it)")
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
