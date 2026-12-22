"""Cryptographic and text-encoding utilities for Battlefleet Gothic: Armada 2 (BFGA2) files.

Provides:
    - In-memory encryption and decryption of byte strings.
    - Text API for the "bfga2_text" format.
    - Convenience helpers for reading and writing BFGA2 text files.
    - File encryption and decryption via CLI.

Format (bfga2_text):
    1. plaintext
    2. utf-16-le encoding
    3. null-byte (0x00) padding (16-byte blocks)
    4. AES-ECB encryption

Can be imported as a library or executed directly from the command line:

    python bfga2_crypto.py <encrypt|decrypt> <source> <destination>
"""

import sys
from pathlib import Path
from Crypto.Cipher import AES

BFGA2_KEY = b"abcdefghijklmnopqrstuvwxyz123456"

# ========================================
# Private Functions
# ========================================

def _validate_key(key: bytes) -> None:
    """Verify that the AES key is bytes of a supported length."""
    if not isinstance(key, bytes):
        raise TypeError("AES key must be bytes.")
    if len(key) not in (16, 24, 32):
        raise ValueError("AES key must be 16, 24, or 32 bytes.")

# ========================================
# Core Functions
# ========================================

def encrypt_bfga2(data: bytes, key: bytes = BFGA2_KEY) -> bytes:
    """Pad raw bytes with null bytes (0x00) to a 16-byte boundary and encrypt with AES-ECB."""
    _validate_key(key)
    # Append 0..15 null bytes so total length is a multiple of 16
    padded = data + b"\x00" * (-len(data) % 16)
    return AES.new(key, AES.MODE_ECB).encrypt(padded)

def decrypt_bfga2(data: bytes, key: bytes = BFGA2_KEY) -> bytes:
    """Decrypt AES-ECB encrypted bytes."""
    _validate_key(key)
    if len(data) % 16 != 0:
        raise ValueError(f"Invalid encrypted data size ({len(data)} bytes); must be a multiple of 16.")
    return AES.new(key, AES.MODE_ECB).decrypt(data)

# ========================================
# Text API (bfga2_text format)
# ========================================

def encode_bfga2_text(text: str, key: bytes = BFGA2_KEY) -> bytes:
    """Encode text as UTF-16-LE and encrypt with AES-ECB (adding necessary null padding)."""
    return encrypt_bfga2(text.encode("utf-16-le"), key)

def decode_bfga2_text(encrypted_data: bytes, key: bytes = BFGA2_KEY) -> str:
    """Decrypt AES-ECB bytes and decode as null-stripped UTF-16-LE text."""
    return decrypt_bfga2(encrypted_data, key).decode("utf-16-le").rstrip("\x00")

# --- Convenience Functions ---

def read_bfga2_text_file(input_file: str | Path, key: bytes = BFGA2_KEY) -> str:
    """Read, decrypt, and decode a UTF-16-LE BFGA2 text file."""
    return decode_bfga2_text(Path(input_file).read_bytes(), key)

def write_bfga2_text_file(output_file: str | Path, text: str, key: bytes = BFGA2_KEY) -> None:
    """Encode text as UTF-16-LE, encrypt with AES-ECB, and write to a file."""
    Path(output_file).write_bytes(encode_bfga2_text(text, key))

# ========================================
# Command-Line Interface
# ========================================

def encrypt_file(input_file: str | Path, output_file: str | Path, key: bytes = BFGA2_KEY) -> None:
    """Encrypt a file to BFGA2 AES-ECB format."""
    data = Path(input_file).read_bytes()
    Path(output_file).write_bytes(encrypt_bfga2(data, key))

def decrypt_file(input_file: str | Path, output_file: str | Path, key: bytes = BFGA2_KEY) -> None:
    """Decrypt a file from BFGA2 AES-ECB format."""
    data = Path(input_file).read_bytes()
    Path(output_file).write_bytes(decrypt_bfga2(data, key))

OPERATIONS = {
    "encrypt": encrypt_file, 
    "decrypt": decrypt_file
}

def main() -> None:
    """Parse CLI arguments and run file encryption or decryption."""
    if len(sys.argv) != 4 or sys.argv[1] not in OPERATIONS:
        modes = "|".join(OPERATIONS)
        print(f"Usage: {sys.argv[0]} <{modes}> <source> <destination>")
        sys.exit(1)

    mode, source, destination = sys.argv[1], sys.argv[2], sys.argv[3]

    try:
        OPERATIONS[mode](source, destination)
    except (OSError, ValueError) as err:
        print(f"Error: {err}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()