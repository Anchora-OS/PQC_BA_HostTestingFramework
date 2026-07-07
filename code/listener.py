import glob
from pathlib import Path
import serial

DEFAULT_DEVICE_PATTERN = "/dev/ttyACM0"
DEFAULT_BAUDRATE = 115200
DEFAULT_TIMEOUT = 5.0
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_LOGFILE = BASE_DIR.parent / "logs" / "usb_log.txt"


class USBListener:
    """
    Manage communication with a USB serial device and optionally persist all
    received data to a log file.

    The listener is responsible for discovering a matching serial device,
    establishing the connection, reading and writing data, and cleaning up
    associated resources when communication ends.
    """

    def __init__(
            self,
            device_pattern=DEFAULT_DEVICE_PATTERN,
            baudrate=DEFAULT_BAUDRATE,
            timeout=DEFAULT_TIMEOUT,
            logfile=DEFAULT_LOGFILE,
    ):
        """
        Initialize the listener configuration.

        :param device_pattern:
            Glob pattern used to locate the target serial device.
        :param baudrate:
            Serial communication speed in bits per second.
        :param timeout:
            Maximum time in seconds to wait for incoming data.
        :param logfile:
            Path to a log file used to persist received data.
        """
        self.device_pattern = device_pattern
        self.baudrate = baudrate
        self.timeout = timeout
        self.logfile = logfile
        self.device = None
        self.serial_port = None
        self._log_handle = None

    def find_device(self):
        """
        Locate the first serial device matching the configured pattern.

        Devices are sorted to ensure deterministic selection when multiple
        matches are available.

        :returns:
            Path of the first matching device, or ``None`` if no device is
            available.
        """
        devices = sorted(glob.glob(self.device_pattern))
        return devices[0] if devices else None

    def connect(self):
        """
        Establish a serial connection to the detected device.

        The connection is configured with the listener settings and prepares
        the control lines required by the target hardware. If logging is
        enabled, the log file is opened for appending.

        :raises FileNotFoundError:
            No matching serial device could be found.
        """
        device = self.find_device()
        if not device:
            raise FileNotFoundError(
                f"No USB serial device found for pattern: {self.device_pattern}"
            )

        self.serial_port = serial.Serial(
            device,
            self.baudrate,
            timeout=self.timeout,
            dsrdtr=True,
            rtscts=False
        )
        self.device = device
        self.serial_port.dtr = True
        self.serial_port.rts = True

        if self.logfile and self._log_handle is None:
            self._log_handle = open(self.logfile, "a")

    def read_line(self):
        """
        Read a single line of text from the serial device.

        Any received data is optionally appended to the configured log file
        before being returned to the caller.

        :returns:
            Decoded text line received from the serial device.

        :raises RuntimeError:
            The serial connection has not been established.
        """
        if self.serial_port is None:
            raise RuntimeError("Serial port is not connected")

        line = self.serial_port.readline().decode(errors="ignore")
        if line and self._log_handle:
            self._log_handle.write(line)
            self._log_handle.flush()
        return line

    def read_bytes(self):
        """
        Read currently available raw bytes from the serial device.

        The method prefers reading all buffered data in a single operation to
        avoid leaving pending bytes in the receive buffer. Received data is
        optionally written to the configured log file.

        :returns:
            Raw bytes received from the serial device.

        :raises RuntimeError:
            The serial connection has not been established.
        """
        if self.serial_port is None:
            raise RuntimeError("Serial port is not connected")

        size = self.serial_port.in_waiting or 1
        data = self.serial_port.read(size)
        if data and self._log_handle:
            self._log_handle.write(data.decode(errors="ignore"))
            self._log_handle.flush()
        return data

    def write_line(self, text):
        """
        Send a line of text to the serial device.

        A trailing newline is enforced to ensure the receiving side processes
        the payload as a complete line-based message.

        :param text:
            Text payload to transmit.

        :raises RuntimeError:
            The serial connection has not been established.
        """
        if self.serial_port is None:
            raise RuntimeError("Serial port is not connected")

        payload = text if text.endswith("\n") else text + "\n"
        self.serial_port.write(payload.encode())
        self.serial_port.flush()

        # Emit transmitted payload to aid development and communication tracing.
        print(f"[Host] Sent: {repr(payload)}")

    def disconnect(self):
        """
        Close the active serial connection.

        Internal connection state is reset regardless of whether the close
        operation succeeds.
        """
        if self.serial_port is not None:
            try:
                self.serial_port.close()
            finally:
                self.serial_port = None
                self.device = None

    def close(self):
        """
        Release all resources associated with the listener.

        This includes terminating the serial connection and closing the log
        file handle when logging is enabled.
        """
        self.disconnect()
        if self._log_handle is not None:
            self._log_handle.close()
            self._log_handle = None
