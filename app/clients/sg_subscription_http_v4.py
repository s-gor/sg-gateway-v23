from __future__ import annotations

import json

from flask import Flask, Response, abort, jsonify, request

from app.clients.qr import ClientQrError, build_qr_svg
from app.clients.subscription_endpoint import endpoint_addresses, with_endpoint
from app.clients.repository import get_client, get_device
from app.clients.sg_subscription import (
    SG_SUBSCRIPTION_FORMAT,
    SG_SUBSCRIPTION_VERSION,
    build_compatible_subscription_body,
    build_compatible_device_subscription_body,
    build_sg_subscription_document,
    build_sg_device_subscription_document,
    build_sg_subscription_text,
    build_sg_device_subscription_text,
)
from app.clients.sg_subscription_store import (
    build_sg_subscription_url,
    build_sg_device_subscription_url,
    get_client_by_subscription_token,
)

PUBLIC_ENDPOINT = "sg_subscription_v1"
INFO_ENDPOINT = "sg_subscription_v1_info"
QR_ENDPOINT = "sg_subscription_v1_qr"
UNIVERSAL_QR_ENDPOINT = "sg_subscription_v1_universal_qr"
PUBLIC_DEVICE_ENDPOINT = "sg_device_subscription_v1"
DEVICE_INFO_ENDPOINT = "sg_device_subscription_v1_info"
DEVICE_QR_ENDPOINT = "sg_device_subscription_v1_qr"
DEVICE_UNIVERSAL_QR_ENDPOINT = "sg_device_subscription_v1_universal_qr"


def _universal_url(client) -> str:
    return build_sg_subscription_url(client)


def _native_url(client) -> str:
    url = _universal_url(client)
    return f"{url}?format=sg" if url else ""


def _json_url(client) -> str:
    url = _universal_url(client)
    return f"{url}?format=json" if url else ""


def _device_for_client(client, device_id: int):
    device = get_device(device_id)
    if device is None or int(device.client_id) != int(client.id) or not device.enabled:
        return None
    return device


def _device_universal_url(client, device) -> str:
    return build_sg_device_subscription_url(client, device)


def _device_native_url(client, device) -> str:
    url = _device_universal_url(client, device)
    return f"{url}?format=sg" if url else ""


def _device_json_url(client, device) -> str:
    url = _device_universal_url(client, device)
    return f"{url}?format=json" if url else ""


def _selected_endpoint() -> tuple[str, str]:
    mode = request.args.get("endpoint", "").strip().lower()
    if mode in {"", "domain"}:
        return "", ""
    if mode not in {"ipv4", "ipv6"}:
        abort(400, description="Unknown subscription endpoint")
    host = endpoint_addresses().get(mode, "")
    if not host:
        abort(409, description="Requested address family is not configured")
    return mode, host


def _endpoint_url(url: str, mode: str) -> str:
    if not url or not mode:
        return url
    return url + ("&" if "?" in url else "?") + "endpoint=" + mode


def _selected_document(document: dict, endpoint: tuple[str, str]) -> dict:
    mode, host = endpoint
    return with_endpoint(document, mode, host) if mode else document


def _endpoint_headers(response, document):
    selected = document.get("endpoint")
    if selected:
        response.headers["X-SG-Subscription-Endpoint"] = selected["family"]
        response.headers["X-SG-Subscription-Omitted"] = str(selected["omitted"])


def _qr_response(url: str):
    mode, _ = _selected_endpoint()
    url = _endpoint_url(url, mode)
    if not url:
        abort(409)
    try:
        svg = build_qr_svg(url)
    except ClientQrError as exc:
        return Response(str(exc), status=409, mimetype="text/plain")
    return Response(svg, mimetype="image/svg+xml")


def register_sg_subscription(app: Flask) -> None:
    if PUBLIC_ENDPOINT not in app.view_functions:
        def feed(token: str):
            client = get_client_by_subscription_token(token)
            if client is None or not client.enabled:
                abort(404)
            endpoint = _selected_endpoint()
            document = _selected_document(build_sg_subscription_document(client), endpoint)
            selected = {"document": document} if endpoint[0] else {}
            mode = request.args.get("format", "").strip().lower()
            if mode == "json":
                body = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
                response = Response(body, content_type="application/json; charset=utf-8")
            elif mode == "sg":
                response = Response(
                    build_sg_subscription_text(client, **selected),
                    content_type="text/plain; charset=utf-8",
                )
            else:
                response = Response(
                    build_compatible_subscription_body(client, **selected),
                    content_type="text/plain; charset=utf-8",
                )
            summary = document.get("summary") or {}
            response.headers["Cache-Control"] = "no-store, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-SG-Subscription-Format"] = SG_SUBSCRIPTION_FORMAT
            response.headers["X-SG-Subscription-Version"] = str(SG_SUBSCRIPTION_VERSION)
            response.headers["X-SG-Subscription-Devices"] = str(summary.get("devices", 0))
            response.headers["X-SG-Subscription-Profiles-Assigned"] = str(summary.get("profiles_assigned", 0))
            response.headers["X-SG-Subscription-Profiles-Ready"] = str(summary.get("profiles_ready", 0))
            _endpoint_headers(response, document)
            return response

        app.add_url_rule(
            "/sg/sub/v1/<token>",
            endpoint=PUBLIC_ENDPOINT,
            view_func=feed,
            methods=["GET"],
        )

    if INFO_ENDPOINT not in app.view_functions:
        def info(client_id: int):
            client = get_client(client_id)
            if client is None:
                abort(404)
            endpoint = _selected_endpoint()
            universal_url = _endpoint_url(_universal_url(client), endpoint[0])
            native_url = _endpoint_url(_native_url(client), endpoint[0])
            if not universal_url:
                return jsonify({
                    "ok": False,
                    "format": SG_SUBSCRIPTION_FORMAT,
                    "version": SG_SUBSCRIPTION_VERSION,
                    "message": "Для клиента не включена SG Subscription",
                }), 409
            return jsonify({
                "ok": True,
                "format": SG_SUBSCRIPTION_FORMAT,
                "version": SG_SUBSCRIPTION_VERSION,
                # Keep the historical field for existing SG clients.
                "url": native_url,
                "compat_url": universal_url,
                # Explicit names are the stable dual-format contract from 022.05 onward.
                "universal_url": universal_url,
                "native_url": native_url,
                "json_url": _endpoint_url(_json_url(client), endpoint[0]),
                "summary": _selected_document(build_sg_subscription_document(client), endpoint)["summary"],
            })

        app.add_url_rule(
            "/api/clients/<int:client_id>/sg-subscription-v1",
            endpoint=INFO_ENDPOINT,
            view_func=info,
            methods=["GET"],
        )

    # Preserve the existing QR endpoint as SG-native for compatibility with
    # already shipped SG clients and live UI patches.
    if QR_ENDPOINT not in app.view_functions:
        def qr(client_id: int):
            client = get_client(client_id)
            if client is None:
                abort(404)
            return _qr_response(_native_url(client))

        app.add_url_rule(
            "/clients/<int:client_id>/sg-subscription-v1/qr",
            endpoint=QR_ENDPOINT,
            view_func=qr,
            methods=["GET"],
        )

    if UNIVERSAL_QR_ENDPOINT not in app.view_functions:
        def universal_qr(client_id: int):
            client = get_client(client_id)
            if client is None:
                abort(404)
            return _qr_response(_universal_url(client))

        app.add_url_rule(
            "/clients/<int:client_id>/sg-subscription-v1/qr/universal",
            endpoint=UNIVERSAL_QR_ENDPOINT,
            view_func=universal_qr,
            methods=["GET"],
        )

    if PUBLIC_DEVICE_ENDPOINT not in app.view_functions:
        def device_feed(token: str, device_id: int):
            client = get_client_by_subscription_token(token)
            if client is None or not client.enabled:
                abort(404)
            device = _device_for_client(client, device_id)
            if device is None:
                abort(404)
            endpoint = _selected_endpoint()
            document = build_sg_device_subscription_document(client, device.id)
            if document is None:
                abort(404)
            document = _selected_document(document, endpoint)
            selected = {"document": document} if endpoint[0] else {}
            mode = request.args.get("format", "").strip().lower()
            if mode == "json":
                body = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
                response = Response(body, content_type="application/json; charset=utf-8")
            elif mode == "sg":
                response = Response(
                    build_sg_device_subscription_text(client, device.id, **selected),
                    content_type="text/plain; charset=utf-8",
                )
            else:
                response = Response(
                    build_compatible_device_subscription_body(client, device.id, **selected),
                    content_type="text/plain; charset=utf-8",
                )
            summary = document.get("summary") or {}
            response.headers["Cache-Control"] = "no-store, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-SG-Subscription-Format"] = SG_SUBSCRIPTION_FORMAT
            response.headers["X-SG-Subscription-Version"] = str(SG_SUBSCRIPTION_VERSION)
            response.headers["X-SG-Subscription-Scope"] = "device"
            response.headers["X-SG-Subscription-Device"] = str(device.id)
            response.headers["X-SG-Subscription-Profiles-Assigned"] = str(summary.get("profiles_assigned", 0))
            response.headers["X-SG-Subscription-Profiles-Ready"] = str(summary.get("profiles_ready", 0))
            _endpoint_headers(response, document)
            return response

        app.add_url_rule(
            "/sg/sub/v1/<token>/device/<int:device_id>",
            endpoint=PUBLIC_DEVICE_ENDPOINT,
            view_func=device_feed,
            methods=["GET"],
        )

    if DEVICE_INFO_ENDPOINT not in app.view_functions:
        def device_info(client_id: int, device_id: int):
            client = get_client(client_id)
            if client is None:
                abort(404)
            device = _device_for_client(client, device_id)
            if device is None:
                abort(404)
            endpoint = _selected_endpoint()
            universal_url = _endpoint_url(_device_universal_url(client, device), endpoint[0])
            native_url = _endpoint_url(_device_native_url(client, device), endpoint[0])
            if not universal_url:
                return jsonify({"ok": False, "message": "Для устройства не включена SG Subscription"}), 409
            document = build_sg_device_subscription_document(client, device.id)
            return jsonify({
                "ok": True,
                "url": native_url,
                "compat_url": universal_url,
                "universal_url": universal_url,
                "native_url": native_url,
                "json_url": _endpoint_url(_device_json_url(client, device), endpoint[0]),
                "summary": _selected_document(document, endpoint)["summary"] if document else {},
            })

        app.add_url_rule(
            "/api/clients/<int:client_id>/devices/<int:device_id>/sg-subscription-v1",
            endpoint=DEVICE_INFO_ENDPOINT,
            view_func=device_info,
            methods=["GET"],
        )

    if DEVICE_QR_ENDPOINT not in app.view_functions:
        def device_qr(client_id: int, device_id: int):
            client = get_client(client_id)
            if client is None:
                abort(404)
            device = _device_for_client(client, device_id)
            if device is None:
                abort(404)
            return _qr_response(_device_native_url(client, device))

        app.add_url_rule(
            "/clients/<int:client_id>/devices/<int:device_id>/sg-subscription-v1/qr",
            endpoint=DEVICE_QR_ENDPOINT,
            view_func=device_qr,
            methods=["GET"],
        )

    if DEVICE_UNIVERSAL_QR_ENDPOINT not in app.view_functions:
        def device_universal_qr(client_id: int, device_id: int):
            client = get_client(client_id)
            if client is None:
                abort(404)
            device = _device_for_client(client, device_id)
            if device is None:
                abort(404)
            return _qr_response(_device_universal_url(client, device))

        app.add_url_rule(
            "/clients/<int:client_id>/devices/<int:device_id>/sg-subscription-v1/qr/universal",
            endpoint=DEVICE_UNIVERSAL_QR_ENDPOINT,
            view_func=device_universal_qr,
            methods=["GET"],
        )

    if not getattr(app, "_sg_subscription_v1_template_context", False):
        def template_context():
            return {
                # Historical aliases stay intact so older patches keep working.
                "sg_subscription_endpoint_addresses": endpoint_addresses,
                "sg_subscription_url": _native_url,
                "sg_subscription_compat_url": _universal_url,
                # New UI must use these explicit names instead of guessing format.
                "sg_subscription_universal_url": _universal_url,
                "sg_subscription_native_url": _native_url,
                "sg_device_subscription_universal_url": _device_universal_url,
                "sg_device_subscription_native_url": _device_native_url,
            }

        app.context_processor(template_context)
        setattr(app, "_sg_subscription_v1_template_context", True)
