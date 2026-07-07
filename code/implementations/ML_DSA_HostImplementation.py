"""
ML-DSA signature verification helpers.

This module validates ML-DSA signatures received through a simple
text-based protocol. All protocol fields are exchanged as Base64-encoded
values and converted into their binary representation before
verification.

The :func:`run` function serves as the protocol entry point and performs
message parsing, input validation, and signature verification.
"""

import base64
import binascii

from implementations.pqc_lib.fips204 import ML_DSA


def _decode_base64(label, payload):
    """
    Decode and validate a Base64-encoded protocol field.

    Early validation ensures malformed protocol messages are rejected
    before cryptographic verification is attempted.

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


def run(text):
    """
    Validate an ML-DSA signature verification request.

    The protocol expects a public key, signature, and message encoded
    as Base64 values separated by ``@`` characters. Verification is
    performed using the configured ML-DSA parameter set.

    :param text:
        Incoming protocol message.

    :returns:
        ``True`` if the signature is valid, otherwise ``False``.
    """
    try:
        parts = text.strip().split("@")
        if len(parts) != 3:
            print("Expected format: base64(pubkey)@base64(signature)@base64(message)")
            return False

        pubkey_b64 = parts[0]
        signature_b64 = parts[1]
        message_b64 = parts[2]

        pubkey_bytes = _decode_base64("public key", pubkey_b64)
        signature_bytes = _decode_base64("signature", signature_b64)
        message_bytes = _decode_base64("message", message_b64)

        # Use a fixed parameter set to ensure consistent verification
        # behaviour across all protocol participants.
        alg_parameter = "ML-DSA-65"
        print(f"[DEBUG] Using ML-DSA parameter: {alg_parameter}")
        mldsa = ML_DSA(alg_parameter)

        # Log payload sizes to simplify troubleshooting of encoding,
        # transport, and interoperability issues.
        print(
            f"[DEBUG] ML-DSA - pub {len(pubkey_bytes)} bytes, sig {len(signature_bytes)} bytes, msg {len(message_bytes)} bytes")

        is_valid = mldsa.verify(pubkey_bytes, message_bytes, signature_bytes)

        if is_valid:
            print("SUCCESS: ML-DSA Signatur ist GÜLTIG!")
            return True
        else:
            print("FAILED: ML-DSA Signatur ist UNGÜLTIG!")
            return False

    except Exception as exc:
        print(f"ML-DSA verification error: {exc}")

        # Preserve the full stack trace to aid investigation of
        # integration and interoperability failures.
        import traceback
        traceback.print_exc()

        return False


if __name__ == "__main__":
    pass
