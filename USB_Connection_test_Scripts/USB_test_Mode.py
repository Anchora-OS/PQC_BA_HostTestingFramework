import select
import sys
import time
import serial

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Delay between reconnect attempts while waiting for a USB device.
RETRY_DELAY_SECONDS = 2

# Allow importing runtime modules from the project code directory.
sys.path.insert(0, str(BASE_DIR.parent / "code"))
from listener import USBListener


def connect_with_retry(listener):
    """
    Establish a connection to a USB device and automatically retry until
    communication becomes available.

    This helper is intended for interactive sessions where device
    availability may change due to reconnects, firmware updates, or board
    resets.

    :param listener:
        Configured USB listener instance used to establish the connection.

    :returns:
        None. The function returns only after a successful connection.
    """
    while True:
        try:
            listener.connect()
            print(f"Connected to {listener.device}")
            return
        except Exception as e:
            print(f"Waiting for USB device ({listener.device_pattern})... {e}")
            time.sleep(RETRY_DELAY_SECONDS)


def test_mode():
    """
    Run an interactive USB passthrough session.

    User input is forwarded directly to the connected device while device
    responses are displayed in real time. The mode is primarily intended
    for manual testing, debugging, and protocol validation.

    :returns:
        None.

    :raises KeyboardInterrupt:
        Handled internally to allow a clean return to the calling menu.
    """
    listener = USBListener()
    connect_with_retry(listener)

    print("\n" + "=" * 60)
    print("TEST MODE - USB Passthrough (Direct Communication)")
    print("=" * 60)
    print("Commands:")
    print("  - Type anything to send to the board")
    print("  - Board responses will appear below")
    print("  - Type 'exit' or 'quit' to return to menu")
    print("  - Press Ctrl+C to return to menu")
    print("=" * 60 + "\n")

    try:
        while True:
            # Poll the console without blocking device communication.
            ready, _, _ = select.select([sys.stdin], [], [], 0.1)
            if ready:
                user_input = sys.stdin.readline().strip()

                if user_input.lower() in {"exit", "quit"}:
                    print("Exiting test mode...\n")
                    break

                if user_input:
                    try:
                        listener.write_line(user_input)
                    except Exception as e:
                        print(f"Error sending to board: {e}")

            # Continuously display responses produced by the device.
            try:
                incoming = listener.read_line()
                if incoming:
                    print(f"[BOARD]-{incoming.rstrip()}")

            # Automatically recover from temporary USB disconnects.
            except serial.SerialException:
                print("Device disconnected. Reconnecting...")
                listener.disconnect()
                connect_with_retry(listener)

            except Exception as e:
                print(f"Read error: {e}")

    except KeyboardInterrupt:
        print("\n\nReturning to menu...\n")

    finally:
        # Ensure communication resources are released before exiting.
        listener.close()
