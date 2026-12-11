"""Opt-in subscription endpoint selection; never changes runtime routing or credentials."""
from __future__ import annotations

from copy import deepcopy
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.connections.public_endpoint import public_ipv4, public_ipv6
from app.net import format_host, format_host_port, global_ip, ip_version

URI_PROFILES = {
    "xray_reality_tcp", "xray_xhttp_reality", "xray_xhttp_tls",
    "xray_hysteria2", "mieru", "anytls", "tuic", "sgnet",
}
CONFIG_PROFILES = {"amneziawg", "amneziawg3", "amneziawg31"}


def endpoint_addresses() -> dict[str, str]:
    """Configured addresses; presence is not a reachability guarantee."""
    return {"ipv4": public_ipv4(), "ipv6": global_ip(public_ipv6(), 6)}


def endpoint_uri(uri: str, host: str) -> str:
    """Replace only the dial authority; keep credentials and query bytes intact."""
    parts = urlsplit(uri)
    if not parts.scheme or not parts.hostname or "@" not in parts.netloc and parts.scheme != "sgnet":
        raise ValueError("Invalid subscription URI")
    userinfo, sep, _ = parts.netloc.rpartition("@")
    port = parts.port
    authority = format_host_port(host, port) if port is not None else format_host(host)
    netloc = (userinfo + sep if sep else "") + authority
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def naive_ipv6_uri(uri: str, host: str) -> str:
    """Keep the original authenticated TLS name while dialing an IPv6 literal."""
    parts = urlsplit(uri)
    if parts.scheme not in {"naive+https", "naive+quic"} or not parts.hostname:
        raise ValueError("Invalid NaiveProxy URI")
    # SG Mobile and SG Client Windows both import sni into sing-box tls.server_name.
    # Preserve the exact existing query bytes and reject ambiguous TLS overrides.
    names = [(k.lower(), v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if k.lower() in {"sni", "servername"}]
    if len(names) > 1:
        raise ValueError("Ambiguous NaiveProxy TLS name")
    tls_name = names[0][1] if names else parts.hostname
    if (not tls_name or len(tls_name) > 253 or ip_version(tls_name) is not None
            or not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                       for label in tls_name.rstrip(".").split("."))):
        raise ValueError("NaiveProxy requires a valid TLS domain")
    query = parts.query
    if not names or names[0][0] != "sni":
        # Canonical sni is supported by both SG clients. Reject the legacy alias
        # rather than exporting conflicting fields to other clients.
        if names:
            raise ValueError("Noncanonical NaiveProxy TLS name")
        query += ("&" if query else "") + urlencode({"sni": tls_name})
    changed = urlsplit(endpoint_uri(uri, host))
    return urlunsplit(changed._replace(query=query))


def endpoint_config(config: str, host: str) -> str:
    """Replace the peer Endpoint only; preserve local addresses, keys and options."""
    result = []
    section = ""
    count = 0
    for line in config.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped.lower()
        key, sep, value = stripped.partition("=")
        if section == "[peer]" and sep and key.strip().lower() == "endpoint":
            original = value.strip()
            old_host, delimiter, raw_port = original.rpartition(":")
            if not delimiter or not old_host or not raw_port.isdigit() or not 1 <= int(raw_port) <= 65535:
                raise ValueError("Invalid peer endpoint")
            newline = "\r\n" if line.endswith("\r\n") else "\n" if line.endswith("\n") else ""
            line = "Endpoint = " + format_host_port(host, int(raw_port)) + newline
            count += 1
        result.append(line)
    if count != 1:
        raise ValueError("Expected exactly one peer endpoint")
    return "".join(result)


def with_endpoint(document: dict, family: str, host: str) -> dict:
    """Return an independent feed with no silent fallback to another family.

    IPv6 NaiveProxy profiles preserve a domain TLS name using the SG clients'
    existing sni support. Legacy explicit IPv4 feed behavior stays unchanged.
    """
    if family not in {"ipv4", "ipv6"} or ip_version(host) != int(family[-1]):
        raise ValueError("Invalid endpoint family")
    result = deepcopy(document)
    omitted = 0
    ready = 0
    for device in result.get("devices", []):
        for profile in device.get("profiles", []):
            if not profile.get("ready"):
                continue
            profile_id = profile.get("id")
            try:
                if profile_id == "naiveproxy" and family == "ipv6" and profile.get("format") == "uri":
                    profile["uri"] = naive_ipv6_uri(profile["uri"], host)
                elif profile_id in URI_PROFILES and profile.get("format") == "uri":
                    profile["uri"] = endpoint_uri(profile["uri"], host)
                elif profile_id in CONFIG_PROFILES and profile.get("format") == "config":
                    profile["config"] = endpoint_config(profile["config"], host)
                else:
                    raise ValueError("Explicit address not supported by this profile")
            except (KeyError, TypeError, ValueError):
                profile["ready"] = False
                profile.pop("uri", None)
                profile.pop("config", None)
                profile.pop("media_type", None)
                profile["endpoint_unavailable"] = True
                omitted += 1
            else:
                ready += 1
    result["summary"]["profiles_ready"] = ready
    result["endpoint"] = {"family": family, "omitted": omitted}
    return result
