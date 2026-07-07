import unittest
from unittest.mock import patch
from pathlib import Path
import sys
import base64

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import load_implementation

IMPLEMENTATIONS_DIR = Path(__file__).resolve().parent.parent / "implementations"


class TestMLKEMImplementation(unittest.TestCase):
    run_func = None
    available = False

    @classmethod
    def setUpClass(cls):
        impl_file = IMPLEMENTATIONS_DIR / "ML-KEM_HostImplementation.py"
        if impl_file.exists():
            cls.run_func = load_implementation(impl_file)
            cls.available = True

    def setUp(self):
        if not self.available:
            self.skipTest("ML-KEM implementation not found")

    def test_ml_kem_empty_input(self):
        result = self.__class__.run_func("")
        self.assertFalse(result)

    def test_ml_kem_invalid_format(self):
        result = self.__class__.run_func("invalidinput")
        self.assertFalse(result)

    def test_ml_kem_invalid_base64(self):
        result = self.__class__.run_func("INIT@!!!")
        self.assertFalse(result)

    def test_ml_kem_valid_format_invalid_key(self):
        valid_b64 = base64.b64encode(b"invalid_key_data").decode()
        result = self.__class__.run_func(f"INIT@{valid_b64}")
        self.assertFalse(result)

    def test_ml_kem_with_wrong_number_of_parts(self):
        valid_b64 = base64.b64encode(b"data").decode()
        result = self.__class__.run_func(f"INIT@{valid_b64}@{valid_b64}")
        self.assertFalse(result)

    def test_ml_kem_chunked_init_emits_chunked_verify(self):
        run_func = self.__class__.run_func
        original_ml_kem = run_func.__globals__["ML_KEM"]
        original_chunk_size = run_func.__globals__["KEM_CHUNK_PAYLOAD_SIZE"]

        captured_lines = []

        class FakeListener:
            def write_line(self, text):
                captured_lines.append(text)

        class FakeMLKEM:
            seen_pubkey = None
            seen_message = None

            def __init__(self, mode):
                self.mode = mode

            def encaps_internal(self, pubkey_bytes, message):
                FakeMLKEM.seen_pubkey = pubkey_bytes
                FakeMLKEM.seen_message = message
                return b"shared-secret-bytes", b"ciphertext-bytes-for-testing"

        pubkey_raw = b"public-key-material-for-chunks"
        pubkey_b64 = base64.b64encode(pubkey_raw).decode()
        chunk_size = 7
        chunks = [pubkey_b64[index:index + chunk_size] for index in range(0, len(pubkey_b64), chunk_size)]

        try:
            run_func.__globals__["ML_KEM"] = FakeMLKEM
            run_func.__globals__["KEM_CHUNK_PAYLOAD_SIZE"] = 8
            run_func._listener = FakeListener()

            with patch('builtins.print'):
                for index, chunk in enumerate(chunks):
                    result = run_func(f"INIT@{index}/{len(chunks)}@{chunk}")
                    self.assertIsNone(result)

            self.assertEqual(FakeMLKEM.seen_pubkey, pubkey_raw)
            self.assertEqual(len(FakeMLKEM.seen_message), 32)
            self.assertGreater(len(captured_lines), 1)
            self.assertTrue(all(line.startswith("@VERIFY@") for line in captured_lines))

            emitted_b64 = "".join(line.split("@", 3)[3] for line in captured_lines)
            self.assertEqual(base64.b64decode(emitted_b64), b"ciphertext-bytes-for-testing")
            self.assertEqual(run_func.__globals__["_active_shared_secret"], b"shared-secret-bytes")
        finally:
            run_func.__globals__["ML_KEM"] = original_ml_kem
            run_func.__globals__["KEM_CHUNK_PAYLOAD_SIZE"] = original_chunk_size
            if hasattr(run_func, "_listener"):
                delattr(run_func, "_listener")


if __name__ == "__main__":
    unittest.main()
