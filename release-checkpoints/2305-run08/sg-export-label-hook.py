"""RUN08: client and device display names without protocol suffixes; stable RUN06 runtime.

Only visible names are changed. URI scheme, authority, credentials, query, ports,
protocol IDs, SG payloads and encoded configs remain untouched.  The protected runtime and all protocol parameters remain unchanged.
"""

import json
import sys
from functools import wraps
from importlib.machinery import PathFinder
from urllib.parse import quote, unquote


_TARGETS = {
    "app.clients.exports",
    "app.clients.sg_subscription",
    "app.mihomo.service",
}
_BUILDERS = {"build_xray_profile_link": 2, "build_anytls_link": 1, "build_tuic_link": 1}


def _strip_export_protocol(value, label, export_cls):
    body = value.body
    if not isinstance(body, str) or "#" not in body:
        return value
    prefix, _, fragment = body.rpartition("#")
    decoded = unquote(fragment)
    if not decoded.startswith(label + " · "):
        return value
    return export_cls(value.filename, value.media_type, prefix + "#" + quote(label, safe=""))


def _patch_exports(module):
    for func_name, device_pos in _BUILDERS.items():
        original = getattr(module, func_name)

        @wraps(original)
        def normalized(*args, __original=original, __device_pos=device_pos, **kwargs):
            result = __original(*args, **kwargs)
            client = args[0] if args else kwargs.get("client")
            device = args[__device_pos] if len(args) > __device_pos else kwargs.get("device")
            if client is None:
                return result
            return _strip_export_protocol(result, module._label(client, device), module.ClientExport)

        setattr(module, func_name, normalized)


def _patch_subscription(module):
    # SG SUB generates names AGAIN after obtaining an already-normalized URI.
    # Its original _subscription_label re-appends VLESS/XHTTP/... every time.
    def label(client_name, device, profile_name):
        # Direct/compatible URI names retain the existing hyphen separator.
        # Primary: AAA-USA; extra device: AAA-USA-TV or AAA-USA-MOB.
        device_name = module._subscription_device_name(device)
        return "-".join(part for part in (str(client_name or "").strip(), device_name) if part)

    module._subscription_label = label

    original_profile_entry = module._profile_entry

    @wraps(original_profile_entry)
    def profile_entry(client, device, spec):
        entry = original_profile_entry(client, device, spec)
        is_primary = bool(getattr(device, "is_primary", True))
        name = str(getattr(device, "name", "") or "").strip()
        client_name = str(getattr(client, "name", "") or "").strip()
        entry["name"] = " · ".join(part for part in (client_name, "" if is_primary else name) if part)
        return entry

    module._profile_entry = profile_entry

    original_config_marker = module._config_marker

    @wraps(original_config_marker)
    def config_marker(profile, device, client_name):
        result = original_config_marker(profile, device, client_name)
        prefix = "# SG-CONFIG "
        if not result.startswith(prefix):
            return result
        value = json.loads(result[len(prefix):])
        value["name"] = module._config_device_label(client_name, device)
        return prefix + json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    module._config_marker = config_marker


def _patch_mihomo(module):
    # YAML requires unique proxy names. Use numbers, never protocol titles,
    # when a device has multiple active transports.
    original = module.build_device_yaml

    @wraps(original)
    def clean_yaml(device_id, access_name):
        value = original(device_id, access_name)
        rows = value.splitlines(keepends=True)
        section = False
        positions = []
        group_positions = []
        for i, row in enumerate(rows):
            stripped = row.rstrip("\r\n")
            if stripped == "proxies:":
                section = True
            elif stripped == "proxy-groups:":
                section = False
            elif section and stripped.startswith("  - name: "):
                positions.append(i)
            elif stripped.startswith("    proxies: ["):
                group_positions.append(i)
        if not positions:
            return value
        label = str(access_name or "").replace('"', "").strip() or f"Access {device_id}"
        names = [label if i == 1 else f"{label} {i}" for i in range(1, len(positions) + 1)]
        yaml_names = [module._yaml_string(name) for name in names]
        for pos, yaml_name in zip(positions, yaml_names):
            line = rows[pos]
            rows[pos] = "  - name: " + yaml_name + ("\n" if line.endswith("\n") else "")
        for pos in group_positions:
            line = rows[pos]
            rows[pos] = "    proxies: [" + ", ".join(yaml_names) + "]" + ("\n" if line.endswith("\n") else "")
        return "".join(rows)

    module.build_device_yaml = clean_yaml


_INSTALLERS = {
    "app.clients.exports": _patch_exports,
    "app.clients.sg_subscription": _patch_subscription,
    "app.mihomo.service": _patch_mihomo,
}


class _HookLoader:
    def __init__(self, original, fullname):
        self.original = original
        self.fullname = fullname

    def create_module(self, spec):
        create = getattr(self.original, "create_module", None)
        return create(spec) if create is not None else None

    def exec_module(self, module):
        self.original.exec_module(module)
        _INSTALLERS[self.fullname](module)


class _HookFinder:
    def find_spec(self, fullname, path=None, target=None):
        if fullname not in _TARGETS:
            return None
        spec = PathFinder.find_spec(fullname, path, target)
        if spec is not None and spec.loader is not None:
            spec.loader = _HookLoader(spec.loader, fullname)
        return spec


if not any(isinstance(item, _HookFinder) for item in sys.meta_path):
    sys.meta_path.insert(0, _HookFinder())
