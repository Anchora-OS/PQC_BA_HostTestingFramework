"""
ML-KEM host-side validation helpers.

This module coordinates ML-KEM key encapsulation and shared-secret
verification through a simple text-based protocol. Large payloads are
transferred in chunks to accommodate transport-layer limitations while
preserving protocol integrity.

The :func:`run` function serves as the protocol entry point and manages
session state across multi-message exchanges.
"""

import base64
import binascii
import secrets
import time

from implementations.pqc_lib.fips203 import ML_KEM

# ML-KEM parameter set used throughout the verification workflow.
KEM_MODE = "ML-KEM-768"

# Maximum payload size per protocol message.
KEM_CHUNK_PAYLOAD_SIZE = 96

# Small transmission delay to reduce the likelihood of overrunning
# constrained receivers during multi-chunk transfers.
KEM_CHUNK_SEND_DELAY_SECONDS = 0.01

_active_shared_secret = None
_active_ciphertext = None
_pending_init_chunks = {}
_pending_init_total = None

# Indicates that a message has been handled internally and does not
# require an external protocol response.
_NO_RESPONSE = object()


def _decode_base64(label, payload):
    """
    Decode and validate a Base64-encoded protocol field.

    Trailing transport artefacts are removed before validation to make
    the parser resilient to line-based communication channels.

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
        sanitized_payload = payload.rstrip()
        while sanitized_payload and sanitized_payload[
            -1] not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=":
            sanitized_payload = sanitized_payload[:-1]
        return base64.b64decode(sanitized_payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(
            f"Invalid base64 for {label}: {exc}"
        ) from exc


def _encode_base64(data):
    """
    Convert binary data into a transport-safe Base64 representation.

    :param data:
        Binary payload to encode.

    :returns:
        Base64-encoded string.
    """
    return base64.b64encode(data).decode()


def _reset_session():
    """
    Clear all protocol state associated with the active ML-KEM exchange.

    This helper is used after successful completion and whenever a
    protocol error makes the current session unreliable.
    """
    global _active_shared_secret
    global _active_ciphertext
    global _pending_init_chunks
    global _pending_init_total

    _active_shared_secret = None
    _active_ciphertext = None
    _pending_init_chunks = {}
    _pending_init_total = None


def _split_into_chunks(text, chunk_size):
    """
    Split a payload into transport-sized chunks.

    Chunking allows large protocol fields to be transferred over
    interfaces with limited message capacity.

    :param text:
        Payload to split.
    :param chunk_size:
        Maximum size of each chunk.

    :returns:
        List of payload chunks.

    :raises ValueError:
        The requested chunk size is not positive.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")

    return [text[index:index + chunk_size] for index in range(0, len(text), chunk_size)] or [""]


def _parse_chunk_header(header, label):
    """
    Validate and parse a chunk sequence descriptor.

    The descriptor identifies the current chunk and the expected total
    number of chunks in the transfer.

    :param header:
        Chunk header in ``index/total`` format.
    :param label:
        Command name associated with the chunk sequence.

    :returns:
        Tuple containing chunk index and total chunk count.
    """
    try:
        index_text, total_text = header.split("/", 1)
        index = int(index_text)
        total = int(total_text)
    except (AttributeError, ValueError) as exc:
        return None

    if index < 0 or total <= 0 or index >= total:
        return None

    return index, total


def _emit_chunked_response(command, payload_b64):
    """
    Transmit a protocol payload using chunked messages.

    Chunking is performed transparently so protocol handlers can operate
    on complete payloads without transport-specific concerns.

    :param command:
        Protocol command associated with the payload.
    :param payload_b64:
        Base64-encoded payload to transmit.
    """
    listener = getattr(run, "_listener", None)
    chunks = _split_into_chunks(payload_b64, KEM_CHUNK_PAYLOAD_SIZE)
    total = len(chunks)

    for index, chunk in enumerate(chunks):
        line = f"@{command}@{index}/{total}@{chunk}"
        if listener is not None:
            listener.write_line(line)
            if KEM_CHUNK_SEND_DELAY_SECONDS > 0:
                time.sleep(KEM_CHUNK_SEND_DELAY_SECONDS)


def _handle_init(parts):
    """
    Start an ML-KEM encapsulation exchange.
      MCU -> Host::

        INIT@base64(mcu_public_key)

    Host -> MCU::

        VERIFY@index/total@base64(ciphertext_chunk)

    The host receives the device public key, generates encapsulation
    material, and returns the resulting ciphertext. The shared secret
    remains internal and is later used for verification.

    The ciphertext is returned to the device, while the derived
    shared secret remains stored locally for later verification.

    :param parts:
        Tokenized protocol command.

    :returns:
        ``False`` when the request is invalid. Otherwise the response is
        transmitted asynchronously through the configured listener.
    """

    global _active_shared_secret
    global _active_ciphertext

    global _pending_init_chunks
    global _pending_init_total

    if len(parts) == 2:
        legacy_payload = parts[1].strip()
        if any(
                char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
                for char in legacy_payload
        ):
            return None

        _reset_session()
        mcu_pubkey_b64 = legacy_payload

    elif len(parts) == 3:
        chunk_info = _parse_chunk_header(parts[1], "INIT")
        if chunk_info is None:
            print("Expected format: INIT@index/total@base64(chunk)")
            return False

        chunk_index, chunk_total = chunk_info
        chunk_payload = parts[2]

        if chunk_index == 0:
            _reset_session()

        if _pending_init_total is None:
            _pending_init_total = chunk_total
        elif _pending_init_total != chunk_total:
            _reset_session()
            return False

        _pending_init_chunks[chunk_index] = chunk_payload

        missing = [i for i in range(chunk_total) if i not in _pending_init_chunks]
        if missing:
            return None

        mcu_pubkey_b64 = "".join(_pending_init_chunks[i] for i in range(chunk_total))
        _pending_init_chunks = {}
        _pending_init_total = None

    else:
        print(
            "Expected format: "
            "INIT@index/total@base64(chunk)"
        )
        print(f"[ML-KEM DEBUG] INIT part count={len(parts)}, parts={parts!r}")
        return False

    mcu_pubkey_bytes = _decode_base64("MCU public key", mcu_pubkey_b64)

    kem = ML_KEM(KEM_MODE)

    # Generate fresh encapsulation input for each exchange to ensure
    # independent session material.
    m = secrets.token_bytes(32)

    shared_secret, ciphertext = kem.encaps_internal(
        mcu_pubkey_bytes,
        m
    )

    _active_shared_secret = shared_secret
    _active_ciphertext = ciphertext

    ciphertext_b64 = _encode_base64(ciphertext)

    print("ML-KEM encapsulation initialized.")
    _emit_chunked_response("VERIFY", ciphertext_b64)

    return None


def _handle_verify(parts):
    """
    Verify a shared secret reported through the legacy verification path.
    Expected format::

        VERIFY@base64(shared_secret)

    This handler exists for compatibility with earlier protocol versions.
    Newer implementations typically report the derived secret through
    ``COMMON_SECRET=...`` messages. (Base64 Format)

    :param parts:
        Tokenized protocol command.

    :returns:
        ``"OK"`` when verification succeeds, otherwise ``False``.
    """

    global _active_shared_secret

    if len(parts) != 2:
        print(
            "Expected format: "
            "VERIFY@base64(shared_secret)"
        )
        return False

    if _active_shared_secret is None:
        print("No active ML-KEM session.")
        return False

    observed_secret = _decode_base64(
        "shared secret",
        parts[1]
    )

    print(
        f"[HOST] Expected : "
        f"{_active_shared_secret.hex().upper()}"
    )

    print(
        f"[MCU ] Received : "
        f"{observed_secret.hex().upper()}"
    )

    if observed_secret == _active_shared_secret:
        print("SUCCESS: ML-KEM shared secrets match.")

        _reset_session()

        # Return an explicit acknowledgement so the device can
        # complete the protocol exchange deterministically.
        return "OK"

    print("FAILED: ML-KEM shared secrets do not match.")

    _reset_session()

    return False


def _handle_device_data_line(text):
    """
    Process device-originated status and verification messages.

     Supported formats::

        COMMON_SECRET=<HEX>
        COMMON_SECRET=<BASE64>

    The handler validates reported shared secrets and manages session
    cleanup once verification has completed.

    :param text:
        Incoming device message.

    :returns:
        Verification result, acknowledgement string, or a control value
        used by the protocol dispatcher.
    """

    global _active_shared_secret

    if text.startswith("COMMON_SECRET="):
        # Receiving a secret without an active session indicates that
        # host and device state are no longer synchronised.
        if _active_shared_secret is None:
            print(
                "[HOST] COMMON_SECRET received "
                "without active session."
            )

            # Reset state to prevent subsequent messages from being
            # evaluated against stale session data.
            _reset_session()

            return False

        observed_text = text.split("=", 1)[1].strip()

        observed = None

        # Prefer hexadecimal decoding because it is the primary format
        # used by embedded debugging output.
        try:
            observed = bytes.fromhex(observed_text)

        # Fall back to Base64 for interoperability with alternative
        # protocol implementations.
        except ValueError:

            try:
                observed = base64.b64decode(
                    observed_text,
                    validate=True
                )

            except Exception:

                print(
                    "COMMON_SECRET format not recognised "
                    "(not HEX or BASE64)"
                )

                _reset_session()

                return False

        print(
            f"[HOST] Expected : "
            f"{_active_shared_secret.hex().upper()}"
        )

        print(
            f"[MCU ] Observed : "
            f"{observed.hex().upper()}"
        )

        if observed == _active_shared_secret:
            print(
                "SUCCESS: ML-KEM shared secrets match "
                "(device reported COMMON_SECRET)."
            )

            # Session state is no longer required after successful
            # verification.
            _reset_session()

            # Explicit acknowledgement allows the device to detect
            # successful completion.
            return "OK"

        print(
            "FAILED: ML-KEM shared secrets do not match "
            "(device reported COMMON_SECRET)."
        )

        _reset_session()

        return False

    return None


def run(text):
    """
    Process an incoming ML-KEM protocol message.

    The dispatcher coordinates chunk handling, session management,
    encapsulation requests, and verification messages.

    :param text:
        Incoming protocol message.

    :returns:
        Protocol response, verification result, or acknowledgement.
    """

    global _active_shared_secret
    global _active_ciphertext

    try:

        s = text.strip()

        # Accept messages with an optional transport-specific prefix.
        if s.startswith("@"):
            normalized = s.lstrip("@")
            s = normalized

        # Process device-originated status messages before attempting
        # command dispatch.
        device_result = _handle_device_data_line(s)

        if device_result is _NO_RESPONSE:
            return None

        if device_result is not None:
            return device_result

        # Parse protocol command after preprocessing and validation.
        parts = s.split("@")

        if not parts:
            return False

        command = parts[0]

        # Handle encapsulation requests.
        if command == "INIT":
            return _handle_init(parts)

        # Handle shared-secret verification requests.
        if command == "VERIFY":
            return _handle_verify(parts)

        # Reject unsupported commands explicitly to aid debugging.
        print(f"Unknown ML-KEM command: {command}")

        return False

    except Exception as exc:

        print(f"ML-KEM error: {exc}")

        # Clear session state after unrecoverable parsing or protocol
        # failures to ensure the next exchange starts cleanly.
        _reset_session()

        return False


if __name__ == "__main__":
    pass
