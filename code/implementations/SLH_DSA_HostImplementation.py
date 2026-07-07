import base64
import binascii

# Import the SLH-DSA implementation used for host-side signature
# verification and interoperability testing.
from implementations.pqc_lib.fips205 import SLH_DSA


def _decode_base64(label, payload):
    """
    Decode and validate a Base64-encoded protocol field.

    :param label:
        Human-readable field name used in validation errors.

    :param payload:
        Base64-encoded value received through the protocol.

    :returns:
        Decoded binary data.

    :raises ValueError:
        If the payload is not valid Base64 data.
    """
    try:
        return base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid base64 for {label}: {exc}") from exc


def run(text):
    """
    Verify an SLH-DSA signature received through the protocol interface.

    Expected format::

        base64(pubkey)@base64(signature)@base64(message)

    The provided public key, signature and message are decoded and
    verified using the configured SLH-DSA parameter set.

    :param text:
        Complete protocol message containing the verification inputs.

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

        # Use the parameter set defined for the target protocol.
        alg_parameter = 'SLH-DSA-SHA2-128s'
        print(f"[DEBUG] Using SLH parameter: {alg_parameter}")

        slhdsa = SLH_DSA(alg_parameter)

        # Log payload sizes to simplify diagnosis of transmission,
        # encoding or truncation issues.
        print(
            f"[DEBUG] SLH-DSA - pub {len(pubkey_bytes)} bytes, sig {len(signature_bytes)} bytes, msg {len(message_bytes)} bytes")

        # An empty context is used to match the device-side
        # verification configuration.
        ctx = b''

        try:
            is_valid = slhdsa.slh_verify(message_bytes, signature_bytes, ctx, pubkey_bytes)

        except Exception as exc:
            # Preserve the complete traceback because failures often
            # originate inside the cryptographic implementation.
            import traceback
            print("SLH-DSA verification exception:")
            traceback.print_exc()
            return False

        if is_valid:
            print(f"SUCCESS: SLH-DSA ({alg_parameter}) Signatur ist GÜLTIG!")
            return True
        else:
            print(f"FAILED: SLH-DSA ({alg_parameter}) Signatur ist UNGÜLTIG!")
            return False

    except Exception as exc:
        print(f"SLH-DSA verification error: {exc}")

        # Preserve unexpected failures to aid protocol and integration
        # debugging.
        import traceback
        traceback.print_exc()

        return False


if __name__ == "__main__":
    pass
