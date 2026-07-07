import unittest
from pathlib import Path
import sys
import base64

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import load_implementation

IMPLEMENTATIONS_DIR = Path(__file__).resolve().parent.parent / "implementations"


class TestSLHDSAImplementation(unittest.TestCase):
    run_func = None
    available = False

    @classmethod
    def setUpClass(cls):
        impl_file = IMPLEMENTATIONS_DIR / "SLH_DSA_HostImplementation.py"
        if impl_file.exists():
            cls.run_func = load_implementation(impl_file)
            cls.available = True

    def setUp(self):
        if not self.available:
            self.skipTest("SLH-DSA implementation not found")

    def test_slh_dsa_empty_input(self):
        result = self.__class__.run_func("")
        self.assertFalse(result)

    def test_slh_dsa_invalid_format(self):
        result = self.__class__.run_func("invalidinput")
        self.assertFalse(result)

    def test_slh_dsa_wrong_number_of_parts(self):
        result = self.__class__.run_func("part1@part2")
        self.assertFalse(result)

    def test_slh_dsa_with_4_parts(self):
        result = self.__class__.run_func("part1@part2@part3@part4")
        self.assertFalse(result)

    def test_slh_dsa_invalid_base64(self):
        result = self.__class__.run_func("!!!@###@$$$")
        self.assertFalse(result)

    def test_slh_dsa_valid_format_invalid_key(self):
        valid_b64 = base64.b64encode(b"invalid_key_data").decode()
        result = self.__class__.run_func(f"{valid_b64}@{valid_b64}@{valid_b64}")
        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
