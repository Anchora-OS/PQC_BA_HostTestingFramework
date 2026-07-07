import unittest
from pathlib import Path
import sys
import base64

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import load_implementation

IMPLEMENTATIONS_DIR = Path(__file__).resolve().parent.parent / "implementations"


class TestRSAPSSImplementation(unittest.TestCase):
    """Test the RSA-PSS implementation"""

    run_func = None
    available = False

    @classmethod
    def setUpClass(cls):
        """Load the RSA implementation once for all tests"""
        impl_file = IMPLEMENTATIONS_DIR / "RSA_PSS_HostImplementation.py"
        if impl_file.exists():
            cls.run_func = load_implementation(impl_file)
            cls.available = True

    def setUp(self):
        if not self.available:
            self.skipTest("RSA-PSS implementation not found")

    def test_rsa_invalid_format(self):
        """Test RSA with invalid input format"""
        result = self.__class__.run_func("invalidinputformat")
        self.assertFalse(result)

    def test_rsa_wrong_number_of_parts(self):
        """Test RSA with wrong number of @ separated parts"""
        result = self.__class__.run_func("part1@part2")
        self.assertFalse(result)

    def test_rsa_with_4_parts(self):
        """Test RSA with too many @ separated parts"""
        result = self.__class__.run_func("part1@part2@part3@part4")
        self.assertFalse(result)

    def test_rsa_invalid_base64(self):
        """Test RSA with invalid base64 input"""
        result = self.__class__.run_func("!!!@###@$$$")
        self.assertFalse(result)

    def test_rsa_valid_format_invalid_key(self):
        """Test RSA with valid format but invalid key data"""
        valid_b64 = base64.b64encode(b"invalid_key_data").decode()
        result = self.__class__.run_func(f"{valid_b64}@{valid_b64}@{valid_b64}")
        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
