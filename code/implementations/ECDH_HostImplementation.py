"""
Host-side ECDH validation utilities.

This module provides helpers for validating board-side ECDH implementations
through a simple text-based protocol. It supports both a production-oriented
P-256 workflow and a simplified toy-curve variant used for education,
debugging, and protocol bring-up.

The :func:`run` function acts as the protocol entry point and dispatches
incoming messages to the appropriate workflow.
"""

import base64
import binascii
import secrets

from cryptography.hazmat.primitives.asymmetric import ec

CURVE = ec.SECP256R1()
_active_private_key = None

# Parameters of the simplified curve used by the board-side training and
# validation implementation. These values are intentionally small and are
# not intended for production cryptographic use.
TOY_P = 9739
TOY_A = 497
TOY_B = 1768
TOY_G = (1804, 5368)

_toy_peer_qx = None
_toy_peer_qy = None
_toy_host_private = None
_toy_host_public = None
_toy_expected_secret = None
_toy_secret_checked = False
_TOY_NO_RESPONSE = object()


def _decode_base64(label, payload):
    """
    Decode and validate a Base64-encoded protocol field.

    Validation is performed immediately so malformed protocol messages
    are rejected before further processing.

    :param label:
        Human-readable field name used in error reporting.
    :param payload:
        Base64-encoded value to decode.

    :returns:
        Decoded binary payload.

    :raises ValueError:
        The supplied value is not valid Base64 data.
    """
    try:
        return base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid base64 for {label}: {exc}") from exc


def _load_public_key(pubkey_bytes):
    """
    Reconstruct a public key from the protocol-specific wire format.

    The protocol transports elliptic curve coordinates as variable-length
    integers to avoid transmitting unnecessary leading zero bytes.

    :param pubkey_bytes:
        Serialized public key payload.

    :returns:
        Parsed elliptic curve public key instance.

    :raises ValueError:
        The payload structure is incomplete or internally inconsistent.
    """
    if len(pubkey_bytes) < 6:
        raise ValueError("Public key too short")

    qx_len = int.from_bytes(pubkey_bytes[:2], "big")
    qx_start = 2
    qx_end = qx_start + qx_len
    if qx_end + 2 > len(pubkey_bytes):
        raise ValueError("Invalid Qx length")

    qy_len = int.from_bytes(pubkey_bytes[qx_end: qx_end + 2], "big")
    qy_start = qx_end + 2
    qy_end = qy_start + qy_len
    if qy_end != len(pubkey_bytes):
        raise ValueError("Invalid Qy length")

    qx = int.from_bytes(pubkey_bytes[qx_start:qx_end], "big")
    qy = int.from_bytes(pubkey_bytes[qy_start:qy_end], "big")
    public_numbers = ec.EllipticCurvePublicNumbers(qx, qy, CURVE)
    return public_numbers.public_key()


def _pack_public_key(public_key):
    """
    Serialize a public key into the protocol transport format.

    Coordinates are length-prefixed so they can be reconstructed
    unambiguously while keeping the payload compact.

    :param public_key:
        Public key to serialize.

    :returns:
        Encoded public key payload.
    """
    public_numbers = public_key.public_numbers()
    qx_bytes = public_numbers.x.to_bytes(32, "big").lstrip(b"\x00") or b"\x00"
    qy_bytes = public_numbers.y.to_bytes(32, "big").lstrip(b"\x00") or b"\x00"

    result = bytearray()
    result.extend(len(qx_bytes).to_bytes(2, "big"))
    result.extend(qx_bytes)
    result.extend(len(qy_bytes).to_bytes(2, "big"))
    result.extend(qy_bytes)
    return bytes(result)


def _derive_shared_secret(private_key, peer_public_key):
    """
    Derive a shared secret from local and peer key material.

    :param private_key:
        Local private key.
    :param peer_public_key:
        Public key received from the communication partner.

    :returns:
        Shared secret produced by the ECDH exchange.
    """
    return private_key.exchange(ec.ECDH(), peer_public_key)


def _toy_inv(value):
    """
    Compute the multiplicative inverse within the toy curve field.

    :param value:
        Field element to invert.

    :returns:
        Modular multiplicative inverse.
    """
    return pow(value % TOY_P, -1, TOY_P)


def _toy_add(p1, p2):
    """
    Add two points on the toy elliptic curve.

    This implementation mirrors the arithmetic used by the board-side
    demonstration code so results can be verified consistently.

    :param p1:
        First curve point.
    :param p2:
        Second curve point.

    :returns:
        Resulting curve point.
    """
    if p1 is None:
        return p2
    if p2 is None:
        return p1

    x1, y1 = p1
    x2, y2 = p2

    if x1 == x2 and (y1 + y2) % TOY_P == 0:
        return None

    if p1 != p2:
        slope = ((y2 - y1) * _toy_inv(x2 - x1)) % TOY_P
    else:
        slope = ((3 * x1 * x1 + TOY_A) * _toy_inv(2 * y1)) % TOY_P

    x3 = (slope * slope - x1 - x2) % TOY_P
    y3 = (slope * (x1 - x3) - y1) % TOY_P
    return (x3, y3)


def _toy_mul(k, point):
    """
    Multiply a curve point by a scalar on the toy curve.

    Scalar multiplication is used for public key generation and
    shared-secret derivation in the toy ECDH workflow.

    :param k:
        Scalar multiplier.
    :param point:
        Curve point to multiply.

    :returns:
        Resulting curve point.
    """
    result = None
    addend = point
    scalar = k

    while scalar > 0:
        if scalar & 1:
            result = _toy_add(result, addend)
        addend = _toy_add(addend, addend)
        scalar >>= 1

    return result


def _toy_format_point(point):
    """
    Convert a toy curve point into its protocol representation.

    :param point:
        Curve point to encode.

    :returns:
        Serialized point representation suitable for transport.
    """
    if point is None:
        return "INF"
    return f"{point[0]},{point[1]}"


def _toy_parse_point(text):
    """
    Parse a toy curve point received through the protocol.

    :param text:
        Serialized point representation.

    :returns:
        Decoded curve point.
    """
    value = text.strip()
    if value == "INF":
        return None
    x_text, y_text = value.split(",", 1)
    return (int(x_text), int(y_text))


def _toy_prepare_response_if_ready():
    """
    Generate the host-side toy ECDH response once sufficient peer data
    has been received.

    Host key material is created lazily so test sessions only generate
    keys when a complete peer public key becomes available.

    :returns:
        Host public point when a response can be generated, otherwise
        ``False`` to indicate additional peer data is required.
    """
    global _toy_host_private, _toy_host_public, _toy_expected_secret

    if _toy_peer_qx is None or _toy_peer_qy is None:
        return False

    peer_point = (_toy_peer_qx % TOY_P, _toy_peer_qy % TOY_P)

    if _toy_host_private is None or _toy_host_public is None:
        # Ensure a usable public point exists before continuing the exchange.
        while True:
            candidate = secrets.randbelow(TOY_P - 2) + 2
            public_point = _toy_mul(candidate, TOY_G)
            if public_point is not None:
                _toy_host_private = candidate
                _toy_host_public = public_point
                break

    shared = _toy_mul(_toy_host_private, peer_point)
    _toy_expected_secret = None if shared is None else str(shared[0])
    return _toy_format_point(_toy_host_public)


def _handle_toy_data_line(text):
    """
    Process protocol messages belonging to the toy ECDH workflow.

    The handler maintains exchange state across multiple messages and
    performs secret verification when both participants have completed
    their calculations.

    :param text:
        Incoming protocol message.

    :returns:
        Protocol response, verification result, sentinel value, or
        ``None`` when the message does not belong to the toy workflow.
    """
    global _toy_peer_qx, _toy_peer_qy, _toy_secret_checked

    if text.startswith("LOCAL_PUBLIC_KEY_QX="):
        _toy_peer_qx = int(text.split("=", 1)[1])
        _toy_secret_checked = False
        return _TOY_NO_RESPONSE

    if text.startswith("LOCAL_PUBLIC_KEY_QY="):
        _toy_peer_qy = int(text.split("=", 1)[1])
        _toy_secret_checked = False
        return _toy_prepare_response_if_ready()

    if text.startswith("LOCAL_PUBLIC_KEY="):
        point = _toy_parse_point(text.split("=", 1)[1])
        if point is not None:
            _toy_peer_qx, _toy_peer_qy = point
        else:
            _toy_peer_qx, _toy_peer_qy = None, None
        _toy_secret_checked = False
        return _toy_prepare_response_if_ready()

    if text.startswith("COMMON_SECRET="):
        if _toy_expected_secret is None or _toy_secret_checked:
            return _TOY_NO_RESPONSE
        observed = text.split("=", 1)[1].strip()
        _toy_secret_checked = True
        print(f"[HOST] TOY ECDH secret observed: {observed}, expected: {_toy_expected_secret}")
        return observed == _toy_expected_secret

    if text.startswith("LOCAL_PRIVATE_SCALAR="):
        # Preserve optional board debug output for protocol traceability.
        return _TOY_NO_RESPONSE

    return None


def _handle_init(parts):
    """
    Start a P-256 ECDH handshake.

    A fresh host key pair is generated and the derived secret is returned
    as part of the verification response sent back to the peer.

    :param parts:
        Tokenized protocol command.

    :returns:
        Verification response string or ``False`` when the command format
        is invalid.
    """
    global _active_private_key

    if len(parts) != 2:
        print("Expected format: INIT@base64(mcu_pubkey)")
        return False

    mcu_pubkey_bytes = _decode_base64("MCU public key", parts[1])
    mcu_public_key = _load_public_key(mcu_pubkey_bytes)

    _active_private_key = ec.generate_private_key(CURVE)
    host_public_key = _active_private_key.public_key()
    shared_secret = _derive_shared_secret(_active_private_key, mcu_public_key)

    host_pub_b64 = base64.b64encode(_pack_public_key(host_public_key)).decode()
    secret_b64 = base64.b64encode(shared_secret).decode()
    response_string = f"VERIFY@{host_pub_b64}@{secret_b64}"

    print("ECDH handshake initialized.")
    print(f"--> response: {response_string}")
    return response_string


def _handle_verify(parts):
    """
    Verify that both participants derived the same shared secret.

    Validation is performed against the private key generated during
    the preceding INIT step.

    :param parts:
        Tokenized protocol command.

    :returns:
        ``True`` when the shared secrets match, otherwise ``False``.
    """
    if len(parts) != 3:
        print("Expected format: VERIFY@base64(mcu_pubkey)@base64(mcu_secret)")
        return False

    if _active_private_key is None:
        print("No active ECDH private key. INIT must run first.")
        return False

    mcu_pubkey_bytes = _decode_base64("MCU public key", parts[1])
    expected_mcu_secret = _decode_base64("MCU shared secret", parts[2])
    mcu_public_key = _load_public_key(mcu_pubkey_bytes)

    python_shared_secret = _derive_shared_secret(_active_private_key, mcu_public_key)
    if python_shared_secret == expected_mcu_secret:
        print(f"SUCCESS: ECDH shared secrets match.")
        return True

    print(f"FAILED: ECDH shared secrets do not match.")
    return False


def run(text):
    """
    Process a protocol message and dispatch it to the appropriate workflow.

    The dispatcher supports toy-curve validation messages, structured ECDH
    commands, and a legacy compatibility mode used by older tooling.

    :param text:
        Incoming protocol message.

    :returns:
        Protocol response, verification result, or ``None`` when no
        response is required.
    """
    try:
        toy_result = _handle_toy_data_line(text.strip())
        if toy_result is _TOY_NO_RESPONSE:
            return None
        if toy_result is not None:
            return toy_result

        parts = text.strip().split("@")
        command = parts[0]

        if command == "INIT":
            return _handle_init(parts)

        if command == "VERIFY":
            return _handle_verify(parts)

        peer_pubkey_b64 = parts[0]
        if "=" in peer_pubkey_b64:
            return None
        if len(parts) not in {1, 2}:
            print(f"Fallback format: base64(pubkey) or base64(pubkey)@base64(secret)")
            return False

        peer_pubkey_bytes = _decode_base64("peer public key", peer_pubkey_b64)
        peer_public_key = _load_public_key(peer_pubkey_bytes)

        private_key = ec.generate_private_key(CURVE)
        shared_secret = _derive_shared_secret(private_key, peer_public_key)

        if len(parts) == 2:
            expected_secret = _decode_base64("expected shared secret", parts[1])
            return shared_secret == expected_secret

        # Legacy mode derives a shared secret for interoperability testing
        # without performing an explicit verification step.
        # print(f"ECDH shared secret derived in legacy mode.")
        # return True

    except Exception as exc:
        print(f"ECDH error: {exc}")
        return False


if __name__ == "__main__":
    pass
