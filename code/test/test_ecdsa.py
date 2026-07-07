import unittest
from pathlib import Path
import sys

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import load_implementation

IMPLEMENTATIONS_DIR = Path(__file__).resolve().parent.parent / "implementations"


class TestECDSAImplementation(unittest.TestCase):
    """Test the ECDSA implementation"""

    run_func = None
    available = False

    @classmethod
    def setUpClass(cls):
        """Load the ECDSA implementation once for all tests"""
        impl_file = IMPLEMENTATIONS_DIR / "ECDSA_HostImplementation.py"
        if impl_file.exists():
            cls.run_func = load_implementation(impl_file)
            cls.available = True

    def setUp(self):
        if not self.available:
            self.skipTest("ECDSA implementation not found")

    def test_ecdsa_empty_input(self):
        """Test ECDSA with empty input"""
        result = self.__class__.run_func("")
        self.assertIsInstance(result, (bool, type(None)))

    def test_ecdsa_invalid_format(self):
        """Test ECDSA with invalid input"""
        result = self.__class__.run_func("invalid_input")
        self.assertIsInstance(result, (bool, type(None)))


if __name__ == "__main__":
    unittest.main()
