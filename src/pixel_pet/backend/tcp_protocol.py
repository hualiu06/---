"""Small, versioned JSON-lines protocol used by the local TCP simulator.

The protocol deliberately has no dependency on Qt or HTTP.  A request and a
response are each encoded as one UTF-8 JSON line, which makes the simulator
easy to inspect with telnet/netcat while retaining a stable envelope for a
future real library service.
"""

from __future__ import annotations

import json
from typing import Any

PROTOCOL_VERSION = 1
MAX_FRAME_BYTES = 1024 * 1024


class TcpProtocolError(ValueError):
    """Raised when a frame is malformed or the server returns an error."""


def encode_frame(payload: dict[str, Any]) -> bytes:
    """Encode one protocol message, including its newline delimiter."""

    try:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise TcpProtocolError("message is not JSON serializable") from exc
    if len(raw) > MAX_FRAME_BYTES:
        raise TcpProtocolError("message exceeds the 1 MiB frame limit")
    return raw + b"\n"


def decode_frame(raw: bytes) -> dict[str, Any]:
    """Decode and validate a single JSON-lines frame."""

    if len(raw) > MAX_FRAME_BYTES:
        raise TcpProtocolError("message exceeds the 1 MiB frame limit")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TcpProtocolError("message is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise TcpProtocolError("message must be a JSON object")
    return value


def request_frame(request_id: str, action: str, payload: dict[str, Any] | None = None) -> bytes:
    return encode_frame(
        {
            "version": PROTOCOL_VERSION,
            "id": request_id,
            "action": action,
            "payload": payload or {},
        }
    )


def response_frame(
    request_id: str | None,
    *,
    data: Any = None,
    error: str | None = None,
) -> bytes:
    body: dict[str, Any] = {"version": PROTOCOL_VERSION, "id": request_id, "ok": error is None}
    if error is None:
        body["data"] = data
    else:
        body["error"] = error
    return encode_frame(body)


__all__ = [
    "MAX_FRAME_BYTES",
    "PROTOCOL_VERSION",
    "TcpProtocolError",
    "decode_frame",
    "encode_frame",
    "request_frame",
    "response_frame",
]
