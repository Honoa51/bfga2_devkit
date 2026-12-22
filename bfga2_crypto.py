"""
AES-ECB encryption and decryption utility with null-byte (0x00) padding.

Provides:
    - In-memory encryption and decryption of byte strings.
    - File encryption and decryption.
    - Convenience functions for reading/writing encoded BFGA2 text files.

Can be imported as a library or executed directly from the command line:

    python bfga2_crypto.py <encrypt|decrypt> <source> <destination>
"""

import sys
from Crypto.Cipher import AES
from pathlib import Path

# ==================================
# Constants
# ==================================
# Default 32-byte (256-bit) AES key. Must be 16, 24, or 32 bytes long.

BFGA2_KEY = b"abcdefghijklmnopqrstuvwxyz123456"

# --- Validation Helpers ---

def _validate_key(key: bytes) -> None:
    """Verify that the AES key is bytes of a supported length."""
    if not isinstance(key, bytes):
        raise TypeError("AES key must be bytes.")
    if len(key) not in (16, 24, 32):
        raise ValueError("AES key must be 16, 24, or 32 bytes.")

# --- Core Cryptographic Functions (In-Memory Bytes) ---

def encrypt_bfga2(data: bytes, key: bytes = BFGA2_KEY) -> bytes:
    """
    Pad raw bytes with null bytes (0x00) to a 16-byte boundary and encrypt with AES-ECB.

    Args:
        data: Raw unencrypted byte string.
        key: 16-, 24-, or 32-byte AES key. Defaults to BFGA2_KEY.

    Returns:
        Encrypted byte string (always a multiple of 16 bytes).
    """
    _validate_key(key)

    # Append 0..15 null bytes so total length is a multiple of 16
    padded = data + b"\x00" * (-len(data) % 16)
    return AES.new(key, AES.MODE_ECB).encrypt(padded)

def decrypt_bfga2(data: bytes, key: bytes = BFGA2_KEY) -> bytes:
    """
    Decrypt AES-ECB encrypted bytes.

    Args:
        data: Encrypted byte string (length must be a multiple of 16).
        key: 16-, 24-, or 32-byte AES key. Defaults to BFGA2_KEY.

    Returns:
        Decrypted raw bytes.
    """
    _validate_key(key)
    if len(data) % 16 != 0:
        raise ValueError(f"Invalid encrypted data size ({len(data)} bytes); must be a multiple of 16.")
    return AES.new(key, AES.MODE_ECB).decrypt(data)

# --- File Operations ---

def _convert_file(input_file: str | Path, output_file: str | Path, transform, key: bytes = BFGA2_KEY) -> None:
    """
    Read a file, transform its contents, and write the result.

    Args:
        input_file: Path to the source file.
        output_file: Path to the destination file.
        transform: Function accepting byte data and an AES key, returning bytes.
        key: AES encryption key. Defaults to BFGA2_KEY

    Safe to use with the same input and output path.
    """
    with open(input_file, "rb") as f_in:
        converted = transform(f_in.read(), key)

    with open(output_file, "wb") as f_out:
        f_out.write(converted)

def encrypt_file(input_file: str | Path, output_file: str | Path, key: bytes = BFGA2_KEY) -> None:
    _convert_file(input_file, output_file, encrypt_bfga2, key)

def decrypt_file(input_file: str | Path, output_file: str | Path, key: bytes = BFGA2_KEY) -> None:
    _convert_file(input_file, output_file, decrypt_bfga2, key)

# --- Convenience File Wrappers ---
def decode_bfag2_text(encrypted_data: bytes, key: bytes) -> str:
    decrypted_data = decrypt_bfga2(encrypted_data, key)
    clean_text = decrypted_data.decode("utf-16-le").rstrip("\x00")
    return clean_text

def read_bfga2_text_file(input_file: str | Path, key: bytes = BFGA2_KEY) -> str:
    """
    Read, decrypt, and decode a BFGA2 text file. (removes null byte padding)

    Args:
        input_file: Path to the encrypted input file.
        key: AES encryption key. Defaults to BFGA2_KEY.

    Returns:
        text: Decrypted text decoded using UTF-16 little-endian encoding stripped of null byte padding.
    """
    with open(input_file, "rb") as f:
        encrypted_data = f.read()

    return decode_bfag2_text(encrypted_data, key)

def write_bfga2_text_file(output_file: str | Path, text: str, key: bytes = BFGA2_KEY) -> None:
    """
    Encode text as UTF-16-LE, encrypts it with AES-ECB, and writes it to a file.

    Args:
        output_file: Path to the encrypted destination file.
        text: Plaintext string to encode and encrypt.
        key: AES encryption key. Defaults to BFGA2_KEY.
    """
    raw_bytes = text.encode("utf-16-le")
    encrypted_data = encrypt_bfga2(raw_bytes, key)

    with open(output_file, "wb") as f:
        f.write(encrypted_data) 

# --- Command-Line Interface ---

def main() -> None:
    """Parse CLI arguments and run file encryption or decryption."""
    if len(sys.argv) != 4 or sys.argv[1] not in ("encrypt", "decrypt"):
        print(f"Usage: {sys.argv[0]} <encrypt|decrypt> <source> <destination>")
        sys.exit(1)

    try:
        operation = encrypt_file if sys.argv[1] == "encrypt" else decrypt_file
        operation(sys.argv[2], sys.argv[3])
    except (OSError, ValueError) as err:
        print(f"Error: {err}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
