import unittest
from pathlib import Path
import sys
import base64
import os

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import load_implementation
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.backends import default_backend

IMPLEMENTATIONS_DIR = Path(__file__).resolve().parent.parent / "implementations"


class TestECDHImplementation(unittest.TestCase):
    run_func = None
    available = False

    @classmethod
    def setUpClass(cls):
        impl_file = IMPLEMENTATIONS_DIR / "ECDH_HostImplementation.py"
        if impl_file.exists():
            cls.run_func = load_implementation(impl_file)
            cls.available = True

    def setUp(self):
        if not self.available:
            self.skipTest("ECDH implementation not found")

    def test_ecdh_empty_input(self):
        result = self.__class__.run_func("")
        self.assertFalse(result)

    def test_ecdh_invalid_format(self):
        result = self.__class__.run_func("invalidinputformat")
        self.assertFalse(result)

    def test_ecdh_with_multiple_parts(self):
        result = self.__class__.run_func("part1@part2@part3@part4")
        self.assertFalse(result)

    def test_ecdh_invalid_base64(self):
        result = self.__class__.run_func("!!!@###")
        self.assertFalse(result)

    def test_ecdh_valid_format_invalid_key(self):
        valid_b64 = base64.b64encode(b"invalid_key_data").decode()
        result = self.__class__.run_func(f"{valid_b64}")
        self.assertFalse(result)

    def test_ecdh_only_pubkey(self):
        qx = b'\x01' * 32
        qy = b'\x02' * 32

        pubkey_bytes = bytearray()
        pubkey_bytes.extend(len(qx).to_bytes(2, "big"))
        pubkey_bytes.extend(qx)
        pubkey_bytes.extend(len(qy).to_bytes(2, "big"))
        pubkey_bytes.extend(qy)

        pubkey_b64 = base64.b64encode(bytes(pubkey_bytes)).decode()
        result = self.__class__.run_func(pubkey_b64)
        self.assertIsInstance(result, (bool, type(None)))


class TestECDHFunctionality(unittest.TestCase):

    def setUp(self):
        impl_file = IMPLEMENTATIONS_DIR / "ECDH_HostImplementation.py"
        if impl_file.exists():
            self.run_func = load_implementation(impl_file)

    def _pack_public_key(self, public_key):
        public_numbers = public_key.public_numbers()

        qx_bytes = public_numbers.x.to_bytes(32, "big")
        qy_bytes = public_numbers.y.to_bytes(32, "big")

        qx_bytes = qx_bytes.lstrip(b'\x00') or b'\x00'
        qy_bytes = qy_bytes.lstrip(b'\x00') or b'\x00'

        qx_len = len(qx_bytes)
        qy_len = len(qy_bytes)
        result = bytearray()
        result.extend(qx_len.to_bytes(2, "big"))
        result.extend(qx_bytes)
        result.extend(qy_len.to_bytes(2, "big"))
        result.extend(qy_bytes)

        return bytes(result)

    def test_ecdh_mutual_secret_computation(self):
        alice_private = ec.generate_private_key(ec.SECP256R1(), default_backend())
        bob_private = ec.generate_private_key(ec.SECP256R1(), default_backend())

        alice_public = alice_private.public_key()
        bob_public = bob_private.public_key()

        alice_shared = alice_private.exchange(ec.ECDH(), bob_public)
        bob_shared = bob_private.exchange(ec.ECDH(), alice_public)

        self.assertEqual(alice_shared, bob_shared,
                         "ECDH failed: both parties should derive the same shared secret")

        self.assertEqual(len(alice_shared), 32)
        self.assertEqual(len(bob_shared), 32)

    def test_ecdh_mcu_initiates_handshake(self):
        alice_private = ec.generate_private_key(ec.SECP256R1(), default_backend())
        alice_public = alice_private.public_key()
        alice_pubkey_b64 = base64.b64encode(self._pack_public_key(alice_public)).decode()

        init_input = f"INIT@{alice_pubkey_b64}"
        bob_response = self.run_func(init_input)

        self.assertIsInstance(bob_response, str, "INIT sollte einen String zurückgeben")
        self.assertTrue(bob_response.startswith("VERIFY@"),
                        "Bob sollte einen VERIFY-String zurückgeben")

        bob_parts = bob_response.split("@")
        self.assertEqual(len(bob_parts), 3, "Bob-Response sollte 3 Teile haben")

        bob_pubkey_b64 = bob_parts[1]
        bob_secret_b64 = bob_parts[2]

        bob_pubkey_bytes = base64.b64decode(bob_pubkey_b64)
        bob_public_key = self._load_public_key_from_zephyr(bob_pubkey_bytes)
        bob_secret = base64.b64decode(bob_secret_b64)

        alice_computed_secret = alice_private.exchange(ec.ECDH(), bob_public_key)

        self.assertEqual(alice_computed_secret, bob_secret,
                         "Beide Seiten sollten das gleiche Shared Secret berechnet haben")

    def test_ecdh_python_verifies_mcu_secret(self):
        mcu_private = ec.generate_private_key(ec.SECP256R1(), default_backend())
        mcu_public = mcu_private.public_key()
        mcu_pubkey_b64 = base64.b64encode(self._pack_public_key(mcu_public)).decode()

        init_input = f"INIT@{mcu_pubkey_b64}"
        python_response = self.run_func(init_input)
        python_parts = python_response.split("@")
        python_pubkey_b64 = python_parts[1]
        python_secret_b64 = python_parts[2]
        python_secret = base64.b64decode(python_secret_b64)

        python_pubkey_bytes = base64.b64decode(python_pubkey_b64)
        python_public_key = self._load_public_key_from_zephyr(python_pubkey_bytes)

        mcu_computed_secret = mcu_private.exchange(ec.ECDH(), python_public_key)

        verify_input = f"VERIFY@{mcu_pubkey_b64}@{base64.b64encode(mcu_computed_secret).decode()}"
        verification_result = self.run_func(verify_input)

        self.assertTrue(verification_result,
                        "Verifizierung sollte True sein - Secrets sind identisch")

    def test_ecdh_python_rejects_wrong_secret(self):
        alice_private = ec.generate_private_key(ec.SECP256R1(), default_backend())
        alice_public = alice_private.public_key()
        alice_pubkey_b64 = base64.b64encode(self._pack_public_key(alice_public)).decode()

        init_input = f"INIT@{alice_pubkey_b64}"
        bob_response = self.run_func(init_input)
        bob_parts = bob_response.split("@")
        bob_pubkey_b64 = bob_parts[1]

        wrong_secret = os.urandom(32)
        verify_input = f"VERIFY@{bob_pubkey_b64}@{base64.b64encode(wrong_secret).decode()}"
        verification_result = self.run_func(verify_input)

        self.assertFalse(verification_result,
                         "Verifizierung sollte False sein - falsches Secret")

    def _load_public_key_from_zephyr(self, pubkey_bytes):
        if len(pubkey_bytes) < 4:
            raise ValueError("Public key too short")
        qx_len = (pubkey_bytes[0] << 8) | pubkey_bytes[1]
        qx_start = 2
        qx_end = qx_start + qx_len
        qy_len = (pubkey_bytes[qx_end] << 8) | pubkey_bytes[qx_end + 1]
        qy_start = qx_end + 2
        qy_end = qy_start + qy_len
        qx = int.from_bytes(pubkey_bytes[qx_start:qx_end], "big")
        qy = int.from_bytes(pubkey_bytes[qy_start:qy_end], "big")
        public_numbers = ec.EllipticCurvePublicNumbers(qx, qy, ec.SECP256R1())
        return public_numbers.public_key()


if __name__ == "__main__":
    unittest.main()
