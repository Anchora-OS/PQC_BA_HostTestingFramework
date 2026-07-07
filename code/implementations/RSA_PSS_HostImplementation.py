import base64
import binascii

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

DEFAULT_RSA_PUBLIC_EXPONENT = 65537


def _decode_base64(label, payload):
    """
    Decode and validate a Base64-encoded protocol field.

    Validation is performed before cryptographic processing to ensure
    malformed transport data is rejected with a descriptive error.

    :param label:
        Human-readable field name used in error messages.

    :param payload:
        Base64-encoded input value.

    :returns:
        Decoded binary data.

    :raises ValueError:
        If the payload is not valid Base64 data.
    """
    try:
        return base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid base64 for {label}: {exc}") from exc


def _load_public_key(pubkey_bytes):
    """
    Load an RSA public key from one of the supported interchange formats.

    Supported formats:

    * Zephyr packed format::

          [2B n_len][n][2B e_len][e]

    * PEM encoded public key
    * DER SubjectPublicKeyInfo public key
    * Raw RSA-2048 modulus (256 bytes)

    Multiple formats are accepted to simplify interoperability between
    embedded firmware and host-side verification tools.

    :param pubkey_bytes:
        Serialized public key data.

    :returns:
        Parsed RSA public key object.

    :raises ValueError:
        If the public key format is not recognised.
    """

    # Prefer the compact Zephyr transport format used by the device.
    if len(pubkey_bytes) >= 4:
        n_len = (pubkey_bytes[0] << 8) | pubkey_bytes[1]
        n_start = 2
        n_end = n_start + n_len
        if n_len > 0 and n_end + 2 <= len(pubkey_bytes):
            e_len = (pubkey_bytes[n_end] << 8) | pubkey_bytes[n_end + 1]
            e_start = n_end + 2
            e_end = e_start + e_len

            if e_len > 0 and e_end == len(pubkey_bytes):
                modulus_int = int.from_bytes(pubkey_bytes[n_start:n_end], "big")
                exponent_int = int.from_bytes(pubkey_bytes[e_start:e_end], "big")
                public_numbers = rsa.RSAPublicNumbers(exponent_int, modulus_int)
                return public_numbers.public_key()

    # Support standard PEM exports for host-side testing and tooling.
    try:
        return serialization.load_pem_public_key(pubkey_bytes)
    except ValueError:
        pass

    # Support DER SubjectPublicKeyInfo encoded keys.
    try:
        return serialization.load_der_public_key(pubkey_bytes)
    except ValueError:
        pass

    # Accept modulus-only exports when the exponent is known in advance.
    if len(pubkey_bytes) == 256:
        modulus_int = int.from_bytes(pubkey_bytes, "big")
        public_numbers = rsa.RSAPublicNumbers(DEFAULT_RSA_PUBLIC_EXPONENT, modulus_int)
        return public_numbers.public_key()

    raise ValueError("Unsupported public key format")


def _verify_with_supported_pss_modes(public_key, signature, message):
    """
    Verify an RSA-PSS signature using compatible salt-length settings.

    Different cryptographic libraries and firmware versions may use
    slightly different RSA-PSS verification parameters. Multiple
    verification modes are therefore attempted to maximise protocol
    interoperability while maintaining signature validation integrity.

    :param public_key:
        RSA public key used for verification.

    :param signature:
        Signature received from the remote party.

    :param message:
        Original signed message.

    :returns:
        ``True`` if the signature is valid, otherwise ``False``.
    """

    pss_salt_options = [padding.PSS.MAX_LENGTH, hashes.SHA256().digest_size]

    # Prefer automatic compatibility mode when available.
    pss_auto = getattr(padding.PSS, "AUTO", None)
    if pss_auto is not None:
        pss_salt_options.insert(0, pss_auto)

    for salt_len in pss_salt_options:
        try:
            public_key.verify(
                signature,
                message,
                padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=salt_len),
                hashes.SHA256(),
            )
            return True
        except InvalidSignature:
            continue

    return False


def run(text):
    """
    Verify an RSA-PSS signature received through the protocol interface.

    Expected format::

        base64(pubkey)@base64(signature)@base64(message)

    The public key, signature and message are decoded, validated and
    verified before a boolean verification result is returned.

    :param text:
        Complete protocol message containing the verification inputs.

    :returns:
        ``True`` if signature verification succeeds, otherwise ``False``.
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

        public_key = _load_public_key(pubkey_bytes)
        return _verify_with_supported_pss_modes(public_key, signature_bytes, message_bytes)
    except Exception as exc:
        print(f"RSA-PSS verification error: {exc}")
        return False


if __name__ == "__main__":
    print(run(""))
