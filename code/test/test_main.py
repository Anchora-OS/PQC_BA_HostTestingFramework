import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import tempfile
import sys

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import (
    load_implementation,
    process_input_line,
    find_python_files,
    ListenerInterface,
    CSVDataAccumulator,
)


class MockListener(ListenerInterface):
    """Mock listener for testing without USB"""

    def __init__(self, lines=None):
        self.lines = lines or []
        self.index = 0
        self.closed = False

    def read_line(self):
        if self.index < len(self.lines):
            line = self.lines[self.index]
            self.index += 1
            return line
        return ""

    def close(self):
        self.closed = True


class TestLoadImplementation(unittest.TestCase):
    """Test the load_implementation function"""

    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.test_path = Path(self.test_dir.name)

    def tearDown(self):
        self.test_dir.cleanup()

    def test_load_valid_implementation(self):
        """Test loading a valid implementation with run function"""
        impl_file = self.test_path / "test_impl.py"
        impl_file.write_text("def run(text):\n    return True\n")

        run_func = load_implementation(impl_file)
        self.assertTrue(callable(run_func))
        self.assertTrue(run_func("test"))

    def test_load_implementation_missing_run_function(self):
        """Test error when run function is missing"""
        impl_file = self.test_path / "no_run.py"
        impl_file.write_text("x = 1\n")

        with self.assertRaises(AttributeError):
            load_implementation(impl_file)

    def test_load_implementation_file_not_found(self):
        """Test error when implementation file doesn't exist"""
        impl_file = self.test_path / "nonexistent.py"

        with self.assertRaises((FileNotFoundError, ImportError)):
            load_implementation(impl_file)


class TestProcessInputLine(unittest.TestCase):
    """Test the process_input_line function"""

    def setUp(self):
        self.mock_run = Mock(return_value=True)

    def test_process_routed_input(self):
        """Test processing input starting with @"""
        with patch('builtins.print'):
            result = process_input_line("@test", self.mock_run)

        self.mock_run.assert_called_once_with("test")
        self.assertTrue(result)

    def test_process_normal_text(self):
        """Test processing input not starting with @"""
        with patch('builtins.print'):
            result = process_input_line("normal text", self.mock_run)

        self.mock_run.assert_not_called()
        self.assertFalse(result)

    def test_process_empty_line(self):
        """Test processing empty lines"""
        with patch('builtins.print'):
            result = process_input_line("", self.mock_run)

        self.mock_run.assert_not_called()
        self.assertFalse(result)


class TestFindPythonFiles(unittest.TestCase):
    """Test the find_python_files function"""

    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.test_path = Path(self.test_dir.name)

    def tearDown(self):
        self.test_dir.cleanup()

    def test_find_python_files_basic(self):
        """Test finding Python files"""
        (self.test_path / "a.py").write_text("x = 1\n")
        (self.test_path / "b.py").write_text("y = 2\n")

        files = find_python_files(self.test_path)
        self.assertEqual(len(files), 2)
        names = [f.name for f in files]
        self.assertEqual(sorted(names), ["a.py", "b.py"])

    def test_find_python_files_excludes_init(self):
        """Test that __init__.py is excluded"""
        (self.test_path / "__init__.py").write_text("")
        (self.test_path / "test.py").write_text("x = 1\n")

        files = find_python_files(self.test_path)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].name, "test.py")

    def test_find_python_files_empty_directory(self):
        """Test finding files in empty directory"""
        files = find_python_files(self.test_path)
        self.assertEqual(files, [])


class TestCSVDataAccumulator(unittest.TestCase):
    """Test CSV measurement handling in the host script"""

    def test_assigns_success_flag_per_run(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            accumulator = CSVDataAccumulator(output_dir=Path(temp_dir))

            accumulator.set_test_successful(True)
            accumulator.set_test_successful(False)

            csv_block = (
                "#start#\n"
                "algorithm,stage,run,time_us,stack_before,stack_after,stack_used_bytes,stack_ok\n"
                "ECDH,keypair generation,1,10,1,2,1,true\n"
                "ECDH,key exchange (send+receive),1,20,2,3,1,true\n"
                "ECDH,shared secret computation,2,30,3,4,1,true\n"
                "ECDH,keypair generation,2,40,4,5,1,true\n"
                "#stop#\n"
            )

            with patch('builtins.print'):
                accumulator.feed_data(csv_block)

            self.assertEqual(len(accumulator.completed_blocks), 1)
            df = accumulator.completed_blocks[0]
            self.assertIn("test_successful", df.columns)
            self.assertEqual(df[df["run"] == 1]["test_successful"].unique().tolist(), [True])
            self.assertEqual(df[df["run"] == 2]["test_successful"].unique().tolist(), [False])

    def test_resets_success_flag_between_batches(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            accumulator = CSVDataAccumulator(output_dir=Path(temp_dir))

            first_block = (
                "#start#\n"
                "algorithm,stage,run,time_us,stack_before,stack_after,stack_used_bytes,stack_ok\n"
                "FIPS205,sign,1,10,1,2,1,true\n"
                "#stop#\n"
            )
            second_block = (
                "#start#\n"
                "algorithm,stage,run,time_us,stack_before,stack_after,stack_used_bytes,stack_ok\n"
                "RSA-PSS,verify,1,20,2,3,1,true\n"
                "#stop#\n"
            )

            with patch('builtins.print'):
                accumulator.set_test_successful(True)
                accumulator.feed_data(first_block)
                accumulator.set_test_successful(False)
                accumulator.feed_data(second_block)

            self.assertEqual(len(accumulator.completed_blocks), 2)
            first_df = accumulator.completed_blocks[0]
            second_df = accumulator.completed_blocks[1]

            self.assertEqual(first_df["test_successful"].unique().tolist(), [True])
            self.assertEqual(second_df["test_successful"].unique().tolist(), [False])


class TestMockListener(unittest.TestCase):
    """Test the MockListener class"""

    def test_mock_listener_basic(self):
        """Test that MockListener works"""
        listener = MockListener(["line1\n", "line2\n"])

        self.assertEqual(listener.read_line(), "line1\n")
        self.assertEqual(listener.read_line(), "line2\n")
        self.assertEqual(listener.read_line(), "")

        listener.close()
        self.assertTrue(listener.closed)


class TestListenerInterface(unittest.TestCase):
    """Test the ListenerInterface abstract class"""

    def test_listener_interface_is_abstract(self):
        """Test that ListenerInterface cannot be instantiated directly"""
        with self.assertRaises(TypeError):
            ListenerInterface()


if __name__ == "__main__":
    unittest.main()
