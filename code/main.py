import importlib.util
import time
import sys
from pathlib import Path
from abc import ABC, abstractmethod

import serial

from listener import USBListener
from csv_data_parser import CSVDataParser

# Import test_mode from USB test module
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "USB_Connection_test_Scripts"))
from USB_test_Mode import test_mode

BASE_DIR = Path(__file__).resolve().parent
IMPLEMENTATIONS_DIR = BASE_DIR / "implementations"
MEASUREMENT_RESULTS_DIR = BASE_DIR.parent / "measurement Results"
RETRY_DELAY_SECONDS = 2


class ListenerInterface(ABC):
    """Interface used to decouple listener I/O from the control flow.

    The concrete listener can be replaced in tests without changing the
    orchestration code.
    """

    @abstractmethod
    def read_line(self):
        """Read one text line from the underlying listener.

        :returns: The next line of text from the listener connected to the Board.
        """
        pass

    @abstractmethod
    def close(self):
        """Release listener resources when session ends.

        """
        pass


class CSVDataAccumulator:
    """Collect incoming CSV fragments until they can be parsed completly.

    The accumulator keeps partial device output in memory so the parser only
    sees complete blocks wrapped by the expected start and stop markers.
    """

    def __init__(self, output_dir=None):
        """Create a CSV accumulator with an optional export directory.

        :param output_dir: Directory used for persisted CSV exports.
        :type output_dir: Path | str | None
        """
        self.buffer = ""
        self.parser = CSVDataParser(output_dir=output_dir)
        self.completed_blocks = []
        self.last_test_successful = None
        self.run_success_results = []

    def set_test_successful(self, test_successful):
        """Store the last execution run() result for the next parsed CSV block.

        :param test_successful: Result returned by the most recent run call.
        :type test_successful: bool | any
        """
        self.last_test_successful = test_successful

        if isinstance(test_successful, bool):
            self.run_success_results.append(test_successful)

    def _consume_test_successful_state(self):
        """Return the pending success state for the CSV block and clear the stored values.

        :returns: A tuple with the collected per-run results and the most
            recent test outcome.
        :rtype: tuple[list[bool], bool | None]
        """
        run_success_results = self.run_success_results
        last_test_successful = self.last_test_successful

        self.run_success_results = []
        self.last_test_successful = None

        return run_success_results, last_test_successful

    def _apply_test_successful_column(self, df):
        """Attach the success state to a parsed CSV block when possible.

        :param df: Parsed CSV data.
        :type df: pandas.DataFrame
        :returns: The updated data frame.
        :rtype: pandas.DataFrame
        """
        run_success_results, last_test_successful = self._consume_test_successful_state()

        if "run" not in df.columns:
            if last_test_successful is not None:
                df["test_successful"] = bool(last_test_successful)
            return df

        if run_success_results:
            run_success_map = {
                index + 1: success for index, success in enumerate(run_success_results)
            }

            def _lookup(run_value):
                try:
                    run_number = int(run_value)
                except (TypeError, ValueError):
                    return None
                return run_success_map.get(run_number)

            df["test_successful"] = df["run"].apply(_lookup)
        elif last_test_successful is not None:
            df["test_successful"] = bool(last_test_successful)

        return df

    def feed_data(self, chunk: str):
        """Feed incomming data chunks into the buffer and emit any complete CSV blocks.

        :param chunk: New device output to merge into the current buffer.
        :type chunk: str
        :returns: Newly parsed CSV blocks.
        :rtype: list[pandas.DataFrame]
        """
        self.buffer += chunk
        new_blocks = []

        # Check for complete #start# ... #stop# blocks
        while "#start#" in self.buffer and "#stop#" in self.buffer:
            start_idx = self.buffer.find("#start#")
            stop_idx = self.buffer.find("#stop#", start_idx)

            if start_idx != -1 and stop_idx != -1:
                # Work on the full framed block so partial output stays buffered.
                block_start = start_idx
                block_end = stop_idx + len("#stop#")
                complete_block = self.buffer[block_start:block_end]

                # Parsing failures are isolated to the current block.
                try:
                    csv_blocks = self.parser.extract_csv_blocks(complete_block)
                    for csv_text in csv_blocks:
                        df = self.parser.parse_csv_block(
                            csv_text,
                        )
                        df = self._apply_test_successful_column(df)
                        new_blocks.append(df)
                        self.completed_blocks.append(df)
                        print(f"\n✓ CSV block parsed successfully: {len(df)} rows")
                except Exception as e:
                    print(f"\n✗ Error parsing CSV block: {e}")

                # Drop the processed fragment so the next block can be handled independently.
                self.buffer = self.buffer[:block_start] + self.buffer[block_end:]
            else:
                break

        return new_blocks

    def get_summary(self):
        """Build a summary across all parsed CSV blocks.

        :returns: Aggregated summary data.
        :rtype: dict
        """
        if self.completed_blocks:
            self.parser.print_summary(self.completed_blocks)
            return self.parser.get_summary(self.completed_blocks)
        return {}

    def save_results(self, filename: str = "device_results.xlsx"):
        """Persist the parsed CSV blocks using the parser's export logic.

        :param filename: Kept for compatibility with older call sites.
        :type filename: str
        :returns: The parser export result, or None when nothing is available.
        """
        if self.completed_blocks:
            return self.parser.save_individual_files(self.completed_blocks)
        return None


class FramedPayloadAccumulator:
    """Assemble marker-delimited payloads from raw serial bytes.

    The device sends public key, signature, and message parts as separate
    sections. This helper waits until all sections are complete before handing
    a payload to the implementation layer.
    """
    PUB_LABEL = b"@PUB\n"
    SIG_LABEL = b"@SIG\n"
    MSG_LABEL = b"@MSG\n"
    END_PUB = b"@END_PUB\n"
    END_SIG = b"@END_SIG\n"
    END_MSG = b"@END_MSG\n"
    END_ALL = b"@END_ALL\n"
    MAX_FIELD_BYTES = 15000

    def __init__(self):
        """Initialize the frame state machine.

        """
        self.active = False
        self.stage = "PUB"
        self.pub = None
        self.sig = None
        self.msg = None

    def start(self):
        """Begin collecting a new framed payload.

        """
        self.active = True
        self.stage = "PUB_DATA"
        self.pub = None
        self.sig = None
        self.msg = None

    def reset(self):
        """Return the accumulator to its idle state.

        """
        self.active = False
        self.stage = "PUB"
        self.pub = None
        self.sig = None
        self.msg = None

    def consume(self, buffer: bytearray):
        """Advance the frame parser using buffered bytes.

        :param buffer: Serial data buffered from the listener.
        :type buffer: bytearray
        :returns: Completed payloads ready for dispatch.
        :rtype: list[str]
        """
        completed_payloads = []

        while True:
            if self.stage == "SIG_LABEL":
                marker = self.SIG_LABEL
                marker_index = self._find_marker(buffer, marker)
                if marker_index == -1:
                    break
                del buffer[: marker_index + self._marker_length(buffer, marker_index, marker)]
                self.stage = "SIG_DATA"

            elif self.stage == "MSG_LABEL":
                marker = self.MSG_LABEL
                marker_index = self._find_marker(buffer, marker)
                if marker_index == -1:
                    break
                del buffer[: marker_index + self._marker_length(buffer, marker_index, marker)]
                self.stage = "MSG_DATA"

            if self.stage == "PUB_DATA":
                marker = self.END_PUB
                marker_index = self._find_marker(buffer, marker)
                if marker_index == -1:
                    if len(buffer) > self.MAX_FIELD_BYTES:
                        raise ValueError("PUB payload too large")
                    break
                self.pub = bytes(buffer[:marker_index]).rstrip(b"\r\n")
                del buffer[: marker_index + self._marker_length(buffer, marker_index, marker)]
                self.stage = "SIG_LABEL"

            elif self.stage == "SIG_DATA":
                marker = self.END_SIG
                marker_index = self._find_marker(buffer, marker)
                if marker_index == -1:
                    if len(buffer) > self.MAX_FIELD_BYTES:
                        raise ValueError("SIG payload too large")
                    break
                self.sig = bytes(buffer[:marker_index]).rstrip(b"\r\n")
                del buffer[: marker_index + self._marker_length(buffer, marker_index, marker)]
                self.stage = "MSG_LABEL"

            elif self.stage == "MSG_DATA":
                marker = self.END_MSG
                marker_index = self._find_marker(buffer, marker)
                if marker_index == -1:
                    if len(buffer) > self.MAX_FIELD_BYTES:
                        raise ValueError("MSG payload too large")
                    break
                self.msg = bytes(buffer[:marker_index]).rstrip(b"\r\n")
                del buffer[: marker_index + self._marker_length(buffer, marker_index, marker)]
                self.stage = "END_ALL"

            elif self.stage == "END_ALL":
                marker = self.END_ALL
                marker_index = self._find_marker(buffer, marker)
                if marker_index == -1:
                    break
                del buffer[: marker_index + self._marker_length(buffer, marker_index, marker)]
                completed_payloads.append(self._build_payload())
                self.reset()
                break

            else:
                break

        return completed_payloads

    def _build_payload(self):
        """Convert the collected frame fields into the payload string.

        :returns: The payload text passed to the implementation layer.
        :rtype: str
        """
        if self.pub is None or self.sig is None or self.msg is None:
            raise ValueError("Incomplete framed payload")

        try:
            pub_text = self.pub.decode("ascii")
            sig_text = self.sig.decode("ascii")
            msg_text = self.msg.decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Framed payload is not ASCII/Base64 clean: {exc}") from exc

        return f"{pub_text}@{sig_text}@{msg_text}"

    @staticmethod
    def _find_marker(buffer: bytearray, marker: bytes):
        """Find a marker while accepting LF or CRLF line endings.

        :param buffer: Buffered bytes to inspect.
        :type buffer: bytearray
        :param marker: Marker to locate.
        :type marker: bytes
        :returns: The marker index, or -1 when it is not present.
        :rtype: int
        """
        index = buffer.find(marker)
        if index != -1:
            return index

        if marker.endswith(b"\n"):
            crlf_marker = marker[:-1] + b"\r\n"
            return buffer.find(crlf_marker)

        return -1

    @staticmethod
    def _marker_length(buffer: bytearray, marker_index: int, marker: bytes):
        """Return the number of bytes consumed by the matched marker.

        if the matched marker is CRLF-terminated, consume the carriage return as well

        :param buffer: Buffered bytes that contain the marker.
        :type buffer: bytearray
        :param marker_index: Index where the marker was found.
        :type marker_index: int
        :param marker: Marker bytes that were matched.
        :type marker: bytes
        :returns: Marker length including a carriage return when present.
        :rtype: int
        """
        if marker.endswith(b"\n") and buffer[marker_index: marker_index + len(marker) + 1] == marker[:-1] + b"\r\n":
            return len(marker) + 1
        return len(marker)


FRAMING_LABELS = {
    "@PUB",
    "@SIG",
    "@MSG",
    "@END_PUB",
    "@END_SIG",
    "@END_MSG",
    "@END_ALL",
}

IGNORED_TEXT_PREFIXES = (
    "[log] DBG: tty_fifo -> ringbuf",
)


def _save_csv_blocks(csv_accumulator, new_blocks):
    if new_blocks:
        saved = csv_accumulator.parser.save_individual_files(new_blocks)
        if saved:
            for p in saved:
                print(f"Saved CSV results: {p}")


def _process_text_chunk(text_chunk: str, run_function, csv_accumulator, framed_payload_accumulator=None):
    for line in text_chunk.splitlines():
        if not line:
            continue

        normalized = line.strip().lstrip("\r")

        if normalized in {"@PUB", "PUB"} and framed_payload_accumulator is not None:
            framed_payload_accumulator.start()
            print("[Host] Framed payload start detected")
            continue

        if normalized in FRAMING_LABELS or normalized.lstrip("@").rstrip() in {label.lstrip("@").rstrip() for label in
                                                                               FRAMING_LABELS}:
            continue

        if "#start#" in line or "#stop#" in line or "#start#" in csv_accumulator.buffer:
            new_blocks = csv_accumulator.feed_data(line + "\n")
            _save_csv_blocks(csv_accumulator, new_blocks)
        else:
            process_input_line(line, run_function)


def _dispatch_framed_payload(payload_text: str, run_function, csv_accumulator):
    try:
        result = run_function(payload_text)
        if hasattr(run_function, "_csv_accumulator"):
            run_function._csv_accumulator.set_test_successful(result)
        if isinstance(result, str) and hasattr(run_function, "_listener"):
            run_function._listener.write_line(result)
        if isinstance(result, bool):
            print(f"run(framed payload)\n -> Test successful ?: {result}\n\n")
        return True
    except Exception as exc:
        print(f"run() failed: {exc}")
        return False


def connect_with_retry(listener):
    while True:
        try:
            listener.connect()
            print(f"Connected to {listener.device}")
            return
        except Exception as e:
            print(f"Waiting for USB device ({listener.device_pattern})... {e}")
            time.sleep(RETRY_DELAY_SECONDS)


def reconnect_with_message(listener, message):
    print(message)
    listener.disconnect()
    connect_with_retry(listener)


def load_implementation(script_path):
    """Load a Python implementation module and return its run function"""
    module_name = f"implementation_{script_path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load implementation: {script_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    run_function = getattr(module, "run", None)
    if not callable(run_function):
        raise AttributeError(f"{script_path.name} must define a callable run(string) function")

    return run_function


def process_input_line(text, run_function):
    """Process an input line and execute run_function if needed. Returns True if processed."""
    text = text.strip()
    if not text:
        return False

    if text in FRAMING_LABELS:
        return False

    if any(text.startswith(prefix) for prefix in IGNORED_TEXT_PREFIXES):
        return False

    if text.startswith("@"):
        routed_text = text[1:]
        try:
            result = run_function(routed_text)
            if hasattr(run_function, "_csv_accumulator"):
                run_function._csv_accumulator.set_test_successful(result)
            if isinstance(result, str) and hasattr(run_function, "_listener"):
                run_function._listener.write_line(result)
            if isinstance(result, bool) or result == "OK":
                success_value = result if isinstance(result, bool) else True
                print(f"run({routed_text!r})\n -> Test successful ?: {success_value}\n\n")
            return True
        except Exception as exc:
            print(f"run() failed: {exc}")
            return False
    elif text.startswith(("INIT@", "VERIFY@", "COMMON_SECRET=")):
        routed_text = text
        try:
            result = run_function(routed_text)
            if hasattr(run_function, "_csv_accumulator"):
                run_function._csv_accumulator.set_test_successful(result)
            if isinstance(result, str) and hasattr(run_function, "_listener"):
                run_function._listener.write_line(result)
            if isinstance(result, bool) or result == "OK":
                success_value = result if isinstance(result, bool) else True
                print(f"run({routed_text!r})\n -> Test successful ?: {success_value}\n\n")
            return True
        except Exception as exc:
            print(f"run() failed: {exc}")
            return False
    else:
        # Just echo the text
        print(text)
        return False


def run_listener(listener, run_function):
    """Generic listener loop that works with any listener implementation"""
    # Editable output path for measurement results (change if needed)
    measurement_results_path = MEASUREMENT_RESULTS_DIR  # <-- edit this path as required
    csv_accumulator = CSVDataAccumulator(output_dir=measurement_results_path)
    framed_payload_accumulator = FramedPayloadAccumulator()
    run_function._csv_accumulator = csv_accumulator
    run_function._listener = listener
    byte_buffer = bytearray()

    try:
        while True:
            try:
                incoming = listener.read_bytes()
                if incoming:
                    byte_buffer.extend(incoming)

                    while True:
                        if framed_payload_accumulator.active:
                            completed_payloads = framed_payload_accumulator.consume(byte_buffer)
                            if completed_payloads:
                                for payload_text in completed_payloads:
                                    _dispatch_framed_payload(payload_text, run_function, csv_accumulator)
                                continue
                            break

                        start_index = FramedPayloadAccumulator._find_marker(byte_buffer,
                                                                            FramedPayloadAccumulator.PUB_LABEL)
                        if start_index != -1:
                            if start_index > 0:
                                prefix_text = byte_buffer[:start_index].decode(errors="ignore")
                                _process_text_chunk(prefix_text, run_function, csv_accumulator,
                                                    framed_payload_accumulator)
                            # Consume the matched marker using the marker-aware length helper
                            del byte_buffer[
                                : start_index + FramedPayloadAccumulator._marker_length(byte_buffer, start_index,
                                                                                        FramedPayloadAccumulator.PUB_LABEL)]
                            framed_payload_accumulator.start()
                            print("[Host] Framed payload start detected")
                            continue

                        newline_index = byte_buffer.rfind(b"\n")
                        if newline_index == -1:
                            break

                        text_chunk = byte_buffer[: newline_index + 1].decode(errors="ignore")
                        del byte_buffer[: newline_index + 1]
                        _process_text_chunk(text_chunk, run_function, csv_accumulator, framed_payload_accumulator)
            except serial.SerialException:
                message = "Device disconnected. Reconnecting..."
                print(message)
                listener.disconnect()
                connect_with_retry(listener)
            except Exception as e:
                print(f"Read error: {e}")

            # Old console-to-USB input path kept here as a disabled reference.
            # ready, _, _ = select.select([sys.stdin], [], [], 0)
            # if ready:
            #     user_input = sys.stdin.readline()
            #     if user_input == "":
            #         break
            #
            #     text = user_input.rstrip("\n")
            #     if text.lower() in {"exit", "quit"}:
            #         break
            #     if text:
            #         listener.write_line(text)
    except KeyboardInterrupt:
        print("\nStopping listener...")
        # Display summary of parsed CSV data
        summary = csv_accumulator.get_summary()
        if summary.get('total_tests', 0) > 0:
            csv_accumulator.save_results()
    finally:
        if hasattr(run_function, "_csv_accumulator"):
            delattr(run_function, "_csv_accumulator")
        if hasattr(run_function, "_listener"):
            delattr(run_function, "_listener")
        listener.close()


def run_usb_listener(run_function):
    """Main entry point for USB listener mode"""
    listener = USBListener()
    connect_with_retry(listener)

    print("USB listener active. Press Ctrl+C to return to the menu")
    print("")

    run_listener(listener, run_function)


def find_python_files(folder):
    if not folder.exists():
        return []

    return sorted(
        path
        for path in folder.rglob("*.py")
        if path.name != "__init__.py"
    )


def print_menu(script_files):
    print("\nAvailable Python files:")

    print("  0. USB Test mode")

    if not script_files:
        print("  (none found in implementations)")
    else:
        for index, script_path in enumerate(script_files, start=1):
            relative_path = script_path.relative_to(BASE_DIR)
            print(f"  {index}. {relative_path}")

    print("  q. Quit")


def run_python_file(script_path):
    print(f"\nSelected {script_path.relative_to(BASE_DIR)}")
    run_function = load_implementation(script_path)
    run_usb_listener(run_function)


def main():
    while True:
        script_files = find_python_files(IMPLEMENTATIONS_DIR)
        print_menu(script_files)

        choice = input("\nChoose a file to run: ").strip().lower()

        if choice in {"q", "quit", "exit"}:
            break

        if choice == "0":
            try:
                test_mode()
            except Exception as exc:
                print(f"Test mode failed: {exc}")
            continue

        try:
            selected_index = int(choice) - 1
        except ValueError:
            print("Invalid choice.")
            continue

        if not 0 <= selected_index < len(script_files):
            print("Invalid choice.")
            continue

        try:
            run_python_file(script_files[selected_index])
        except Exception as exc:
            print(f"Execution failed: {exc}")


if __name__ == "__main__":
    main()
