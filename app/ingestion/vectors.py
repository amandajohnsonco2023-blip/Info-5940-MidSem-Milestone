"""The stored embedding format, shared with U3 (NFR design UT5, Q11: A; P-6.15).

Little-endian float32, 4 bytes per value. Pure.
"""

import struct


def pack_vector(vector: list[float]) -> bytes:
    return struct.pack(f"<{len(vector)}f", *vector)


def unpack_vector(data: bytes) -> list[float]:
    if len(data) % 4:
        raise ValueError("Embedding bytes must be a multiple of 4")
    return list(struct.unpack(f"<{len(data) // 4}f", data))
