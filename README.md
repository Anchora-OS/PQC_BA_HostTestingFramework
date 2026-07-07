# PQC_BA_HostTestingFramework

**Post Quantum Cryptography on Embedded Systems**  
Bachelor thesis from Julien Wyss and Hofer Levin <br>
06. June 2026

This repository contains a comprehensive host-side tooling framework for running and collecting post-quantum cryptography (PQC) test measurements from an STM32 board via USB.

---

## Table of Contents

- [PQC\_BA\_HostTestingFramework](#pqc_ba_hosttestingframework)
  - [Table of Contents](#table-of-contents)
  - [Summary](#summary)
  - [Affiliation](#affiliation)
  - [Key Features](#key-features)
  - [Repository Layout](#repository-layout)
  - [How to Use](#how-to-use)
  - [How to Start Development](#how-to-start-development)
    - [Setup and Dependencies](#setup-and-dependencies)
    - [Supported Algorithms](#supported-algorithms)
    - [Protocols Supported](#protocols-supported)
      - [1) Framed Multi-part Payloads](#1-framed-multi-part-payloads)
      - [2) Chunked INIT / VERIFY Protocol](#2-chunked-init--verify-protocol)
      - [3) Common Secret Confirmation](#3-common-secret-confirmation)
    - [CSV Measurement Format](#csv-measurement-format)
  - [Testing \& Quality Metrics](#testing--quality-metrics)
  - [Project Documentation](#project-documentation)
  - [Development Notes and Troubleshooting](#development-notes-and-troubleshooting)
  - [Credit and Disclaimer](#credit-and-disclaimer)
  - [License](#license)

---

## Summary

The host setup is implemented in this repository and contains the Python application code, automated tests, and the measurement results generated during functional and performance testing of the cryptographic algorithms.

The central entry point is `code/main.py`, which provides a command-line menu, handles incoming USB data from the board, and forwards the relevant content to the selected implementation files where they are processed, returned, or evaluated. Each implementation file contains the host-side logic for one algorithm. In addition, the repository includes a USB test mode for checking the serial connection independently of the algorithm-specific execution.

The host also collects the measurement data transmitted by the board, summarizes it, and stores it in the `measurement Results/` directory as CSV files. All USB traffic is logged in `logs/usb_log.txt` for debugging.

---

## Affiliation

This repository was developed as a counterpart to the PQC_BA_Zephyrproject, which contains the project code running on the embedded STM32 board that is connected via USB to this host enviroment.  
Repository via: [PQC_BA_Zephyrproject](https://github.zhaw.ch/PQC-on-Microcontrollers/PQC_BA_Zephyrproject.git)

The task of the host is to verify the board output and detect possible implementation errors. Using a different language, a different implementation, and an independent reference flow lowers the risk that the same bug exists on both sides, ensuring a highly reliable test result.

Find further dokumentation at [Project Documentation](#project-documentation)

---

## Key Features

This repository provides:

- **USB Listener:** Buffers raw CDC-ACM bytes and reconstructs complete logical payloads (`code/main.py`, `code/listener.py`).
- **Algorithm Verification:** Per-algorithm host verification and encapsulation implementations in `code/implementations/`.
- **Measurement Extraction:** A CSV extractor and writer to collect measurement blocks sent by the device and save per-run CSV files (`code/csv_data_parser.py`).
- **PQC Reference Library:** A PQC reference library used by the host implementations to verify the embedded cryptographic outputs (`code/implementations/pqc_lib/`).

---

## Repository Layout

- `code/main.py` — Main listener loop, framed payload accumulator, CSV accumulator, and menu.
- `code/listener.py` — `USBListener` abstraction for serial I/O.
- `code/csv_data_parser.py` — CSV extraction, parsing, and file saving.
- `code/implementations/` — Implementations that expose a `run(text)` function:
	- `ECDH_HostImplementation.py` — ECDH flow and backward-compatible formats (SECP256R1).
	- `ECDSA_HostImplementation.py` — ECDSA verification using `cryptography` (SECP256R1, SHA-256).
	- `RSA_PSS_HostImplementation.py` — RSA-PSS verification using `cryptography` (PEM/DER/raw formats).
	- `ML-KEM_HostImplementation.py` — FIPS203 / ML-KEM host flow (INIT/VERIFY chunking, COMMON_SECRET handling).
	- `ML_DSA_HostImplementation.py` — FIPS204 / ML-DSA verification (uses `pqc_lib/fips204.py`).
	- `SLH_DSA_HostImplementation.py` — FIPS205 / SLH-DSA verification (uses `pqc_lib/fips205.py`).
	- `example_minimal.py` — Minimal example to demonstrate the `run(text)` behavior.
- `code/implementations/pqc_lib/` — Reference implementations for FIPS203, FIPS204, and FIPS205.
- `code/test/` — Unit tests for the host-side verification logic.
- `measurement Results/` — Parsed CSV files summarizing measurement data.
- `logs/usb_log.txt` — Raw USB traffic capture.
- `USB_Connection_test_Scripts/` — Scripts and modules used to test the USB connection independent of cryptography tests.

---

## How to Use

1. **Connect the Board:** Plug the STM32 board in via USB. On Linux, it typically appears as `/dev/ttyACMX` (e.g., `/dev/ttyACM0`).
2. **Start the Listener:** Run the main Python script from the root of the repository:
   
   ```bash
   ./run_main.sh

   # Or using the local Python utility
   ./venv/bin/python code/main.py
   ```
3. **Select Execution Mode:** Choose the desired algorithm implementation (e.g., ML-KEM, ECDSA, RSA-PSS) or the USB Test Mode from the interactive command-line menu.

   ![Execution Menu Screenshot](Pictures/Picture_MainMenu_PQC_BA_HostTestingFramework.png)
   
4. **Execution Flow:** The listener will route incoming lines starting with `@` (or reconstructed framed payloads) to the selected `run(text)` function.
5. **Results:** The terminal will display test outcomes. Verification implementations will return `True` (success), `False` (failure), `None` (for ignored outputs), or `OK` depending on the protocol status. Data and summaries will be written to `measurement Results/`.

---

## How to Start Development

### Setup and Dependencies

Primary dependencies are listed in `requirements.txt`. Key packages include:
- `pyserial` (3.5) — USB and serial communication
- `cryptography` (46.0.7) — Core ECDH, ECDSA, and RSA-PSS functionality
- `pycryptodome` (3.23.0) — Extended cryptographic support used by `pqc_lib`
- `pandas` (3.0.2) — CSV parsing, processing, and summaries
- `openpyxl` (3.1.5) — Optional Excel dataset outputs

The project requires **Python 3.12.3** (or a compatible 3.12.x version).

**Installation steps:**
```bash
# Create a virtual environment
python3 -m venv venv

# Activate the environment
source venv/bin/activate  # On Linux/macOS
# .\venv\Scripts\activate  # On Windows

# Install dependencies
pip install -r requirements.txt
```

### Supported Algorithms

The current stack allows testing and verification of the following cryptographic algorithms:
- **Classical Crypto:** ECDH (SECP256R1), ECDSA (SECP256R1, SHA-256), RSA-PSS.
- **Post-Quantum Crypto (NIST FIPS Standards):** ML-KEM (FIPS 203), ML-DSA (FIPS 204), and SLH-DSA (FIPS 205).

### Protocols Supported

The host framework uses specifically shaped payloads to communicate with the embedded board:

#### 1) Framed Multi-part Payloads
Useful for signature verification and large cryptographic messages. Data is enclosed between explicit markers:
- `@PUB` ... `@END_PUB`
- `@SIG` ... `@END_SIG`
- `@MSG` ... `@END_MSG`
- `@END_ALL` — the host passes the successfully extracted base64 data to the `run(text)` wrapper as `base64(pub)@base64(sig)@base64(msg)`.

#### 2) Chunked INIT / VERIFY Protocol
Used primarily for ML-KEM (FIPS203) to prevent USB buffer overflows on large base64 strings.
- **INIT Chunk:** `INIT@{index}/{total}@<base64_chunk>`
- **VERIFY Chunk:** `VERIFY@{index}/{total}@<base64_chunk>`
- The host reassembles INIT chunks, performs the necessary host-side encapsulation operations, retains the shared secret, and replies via VERIFY.

#### 3) Common Secret Confirmation
During Key Encapsulation testing, the board decapsulates a ciphertext to derive a shared secret, emitting `COMMON_SECRET=<HEX>` (or `<BASE64>`). The host compares this to its local derived secret and replies to assert success.

### CSV Measurement Format

The device can send hardware-recorded metrics packaged in CSV formats to document footprint and timing structures:

```text
#start#
algorithm,stage,run,time_us,stack_before,stack_after,stack_used_bytes,stack_ok
... (data rows) ...
#stop#
```

The host parses blocks encased in `#start#` and `#stop#`, attempting type coercion, saving files dynamically to `measurement Results/`, and appending test boolean outcomes (`test_successful` column) mapping back from the execution loops in `main.py`.

---

## Testing & Quality Metrics

Consistent quality across the test framework verifies the soundness of operations acting against the embedded applications.

Unit tests are implemented under `code/test/` to verify algorithm verification routines locally.
You can execute tests with `pytest`:

```bash
# Run all host-side tests
python -m pytest -q

# Maybe you need to first install pytest
pip install pytest

# Run an isolated algorithm test suite
pytest code/test/test_ml_kem.py -q
```
Test execution of all host-side tests should result
in the successful completion of 48 tests, as seen below.

![PyTest Screenshot](Pictures/Picture_PyTest_PQC_BA_HostTestingFramework.png)


Adding `pytest-cov` allows exporting coverage reports to track uncovered branches in host implementations.

---

## Project Documentation

Detailed code-level instructions have been maintained natively via reStructuredText (reST) format docstrings located directly below class and function signatures. This enables auto-generation for external sites/compilers like Sphinx and serves as live documentation.

For full Project documentation please see <br>
[Bachelor Thesis: Post Quantum Cryptography on Embedded Systems](https://github.zhaw.ch/PQC-on-Microcontrollers/PQC_BA_Zephyrproject/blob/a9101a9e0b001126c7fda937e06dd11a00620328/documentation/BA%20FS%2026_kuex_168.pdf)

Documentation regarding board implementation belongs natively to the<br> [PQC_BA_Zephyrproject](https://github.zhaw.ch/PQC-on-Microcontrollers/PQC_BA_Zephyrproject.git) repository.

---

## Development Notes and Troubleshooting

- **Payload Corruption:** If base64 payloads look corrupted or raise decode errors, the device may be sending large strings overrunning the USB CDC-ACM buffers. Switch the device implementation to the chunked INIT/VERIFY protocol variant to slice data strings accordingly.
- **USB Noise:** Serial transport can fragment reads. Though the host buffers bytes to reassemble frames, stray or poorly placed "printing/debug" logic emitted by the embedded device can abruptly sever sequence flows. Suppress print calls mid-data.
- **CSV `test_successful` Desyncs:** If values are mapped incorrectly, it is likely the sequence order of the CSV dump vs the end run marker. The device should emit the CSV envelope *after* generating testing states.
- **CSV File Overwrite**: The script may save results from a new batch test without incrementing the CSV file counter, thereby overwriting the previously saved measurements. It is recommended to always move or rename the CSV file shortly after a test batch has finished.


---

## Credit and Disclaimer

**Credit:**  
This project leverages [mjosaarinen/py-acvp-pqc](https://github.com/mjosaarinen/py-acvp-pqc) repository to obtain and exercise the NIST reference Python implementations for Kyber, Dilithium, and SPHINCS+. The classical host-side routines (RSA-PSS, ECDSA, ECDH) are routed locally via the Python `cryptography` package mapped around small format-handling wrappers.

**Disclaimer:**  
All program code and technical text enclosed in this project were supported by LLMs (such as ChatGPT, Gemini, and GitHub Copilot) taking roles across code generation, syntax validation, textual refactoring, explanation, and auto-completion workflows.

---

## License

No explicit license is included in this repository. Add a formal license (e.g., MIT, Apache 2.0, GPL) if public broadcasting or reuse is planned.
