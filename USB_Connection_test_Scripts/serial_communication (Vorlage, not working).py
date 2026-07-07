# this file is a blueprint and not working. 
# it is intended to be used as a template for the implementation of the serial communication between the host and the board.

import serial
import time
from serial import Serial

PORT: str = "/dev/ttyACM1"
BAUD: int = 115200


def open_serial() -> Serial:
    ser: Serial

    while True:
        try:
            print("Try to open Port...")
            ser = serial.Serial(PORT, BAUD, timeout=0.1)
            time.sleep(2)
            ser.setDTR(True)
            print("Connected!\n")
            return ser

        except serial.SerialException:
            print("Port not available, retry ...")
            time.sleep(2)


def main() -> None:
    ser: Serial = open_serial()
    buffer: str = str()
    data: bytes
    text: str
    msg: str
    response: str

    while True:
        try:
            if not ser.is_open:
                raise serial.SerialException("Port closed")

            data = ser.read_all()

            if not data:
                continue

            text = data.decode("utf-8", errors="ignore")
            buffer += text

            if "\n" in buffer:
                msg, buffer = buffer.split("\n", 1)
                msg = msg.strip()

                if msg:
                    print("RX:", msg)

                    response = msg + "\n"
                    ser.write(response.encode('utf-8'))
                    ser.flush()

                    print("TX:", response)


        except (serial.SerialException, OSError) as e:
            print(f"\n⚠️ Lost connection ({e})! Reconnect...\n")

            try:
                ser.close()
            except Exception:
                pass

            ser.close()
            ser = open_serial()


if __name__ == "__main__":
    main()
