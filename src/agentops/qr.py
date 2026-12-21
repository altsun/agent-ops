"""Small QR Code (Model 2) encoder used by the phone-connect command.

The encoder is a Python port of the byte-mode path of Project Nayuki's
qrcodegen 1.x (https://www.nayuki.io/page/qr-code-generator-library), which is
distributed under the MIT License.  The original notice follows.

QR Code generator library (TypeScript)
Copyright (c) Project Nayuki.
SPDX-License-Identifier: MIT

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

from __future__ import annotations

from dataclasses import dataclass

# Indexed by error-correction ordinal (L=0, M=1, Q=2, H=3) then version 1..40.
# Table 9 of ISO/IEC 18004, as reproduced by qrcodegen.
_ECC_CODEWORDS_PER_BLOCK: tuple[tuple[int, ...], ...] = (
    (-1, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28,
     28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    (-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26,
     26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),
    (-1, 13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30,
     28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    (-1, 17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28,
     30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
)
_NUM_ERROR_CORRECTION_BLOCKS: tuple[tuple[int, ...], ...] = (
    (-1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12,
     12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25),
    (-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20,
     21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49),
    (-1, 1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20, 23, 23, 25,
     27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68),
    (-1, 1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25, 25, 34, 30,
     32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81),
)
_ECC_FORMAT_BITS = {"L": (0, 1), "M": (1, 0), "Q": (2, 3), "H": (3, 2)}
_MAX_VERSION = 40


class QrEncodeError(ValueError):
    """The payload cannot be represented as a QR Code version 1..40."""


@dataclass(frozen=True)
class QrCode:
    """A square QR module matrix; ``True`` is a dark module."""

    version: int
    mask: int
    modules: tuple[tuple[bool, ...], ...]

    @property
    def size(self) -> int:
        return len(self.modules)


def encode_qr(payload: str | bytes, *, error_correction: str = "M",
              mask: int | None = None) -> QrCode:
    """Encode one byte-mode segment using QR Code Model 2.

    ``mask=None`` selects the lowest-penalty mask using the usual four rules.
    """
    if error_correction not in _ECC_FORMAT_BITS:
        raise QrEncodeError("error correction must be L, M, Q or H")
    if mask is not None and not 0 <= mask <= 7:
        raise QrEncodeError("mask must be 0..7 or None")
    ordinal, format_bits = _ECC_FORMAT_BITS[error_correction]
    data = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
    version = _choose_version(len(data), ordinal)
    if version is None:
        raise QrEncodeError("payload does not fit in QR Code version 40")
    data_codewords = _make_data_codewords(data, version, ordinal)
    raw_codewords = _add_ecc_and_interleave(data_codewords, version, ordinal)
    modules, chosen = _draw_matrix(version, raw_codewords, format_bits, mask)
    return QrCode(
        version=version,
        mask=chosen,
        modules=tuple(tuple(row) for row in modules),
    )


def _choose_version(byte_count: int, ordinal: int) -> int | None:
    for version in range(1, _MAX_VERSION + 1):
        count_bits = 8 if version <= 9 else 16
        used_bits = 4 + count_bits + 8 * byte_count
        if used_bits <= _get_num_data_codewords(version, ordinal) * 8:
            return version
    return None


def _get_num_raw_data_modules(version: int) -> int:
    if not 1 <= version <= _MAX_VERSION:
        raise QrEncodeError("version out of range")
    result = (16 * version + 128) * version + 64
    if version >= 2:
        num_align = version // 7 + 2
        result -= (25 * num_align - 10) * num_align - 55
        if version >= 7:
            result -= 36
    return result


def _get_num_data_codewords(version: int, ordinal: int) -> int:
    return (
        _get_num_raw_data_modules(version) // 8
        - _ECC_CODEWORDS_PER_BLOCK[ordinal][version]
        * _NUM_ERROR_CORRECTION_BLOCKS[ordinal][version]
    )


def _append_bits(value: int, length: int, bits: list[int]) -> None:
    if length < 0 or length > 31 or value >> length:
        raise QrEncodeError("value out of range")
    for i in range(length - 1, -1, -1):
        bits.append((value >> i) & 1)


def _make_data_codewords(data: bytes, version: int, ordinal: int) -> list[int]:
    count_bits = 8 if version <= 9 else 16
    bits: list[int] = []
    _append_bits(0b0100, 4, bits)  # byte mode
    _append_bits(len(data), count_bits, bits)
    for byte in data:
        _append_bits(byte, 8, bits)
    capacity_bits = _get_num_data_codewords(version, ordinal) * 8
    if len(bits) > capacity_bits:
        raise QrEncodeError("data exceeds selected version capacity")
    bits.extend([0] * min(4, capacity_bits - len(bits)))
    bits.extend([0] * ((8 - len(bits) % 8) % 8))
    pad = 0xEC
    while len(bits) < capacity_bits:
        _append_bits(pad, 8, bits)
        pad ^= 0xEC ^ 0x11
    codewords = [0] * (capacity_bits // 8)
    for i, bit in enumerate(bits):
        codewords[i >> 3] |= bit << (7 - (i & 7))
    return codewords


def _rs_multiply(x: int, y: int) -> int:
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_divisor(degree: int) -> list[int]:
    if not 1 <= degree <= 255:
        raise QrEncodeError("invalid Reed-Solomon degree")
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(len(result)):
            result[j] = _rs_multiply(result[j], root)
            if j + 1 < len(result):
                result[j] ^= result[j + 1]
        root = _rs_multiply(root, 2)
    return result


def _rs_remainder(data: list[int], divisor: list[int]) -> list[int]:
    result = [0] * len(divisor)
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        for i, coef in enumerate(divisor):
            result[i] ^= _rs_multiply(coef, factor)
    return result


def _add_ecc_and_interleave(data: list[int], version: int, ordinal: int) -> list[int]:
    if len(data) != _get_num_data_codewords(version, ordinal):
        raise QrEncodeError("wrong number of data codewords")
    num_blocks = _NUM_ERROR_CORRECTION_BLOCKS[ordinal][version]
    block_ecc_len = _ECC_CODEWORDS_PER_BLOCK[ordinal][version]
    raw_codewords = _get_num_raw_data_modules(version) // 8
    num_short_blocks = num_blocks - raw_codewords % num_blocks
    short_block_len = raw_codewords // num_blocks
    divisor = _rs_divisor(block_ecc_len)
    blocks: list[list[int]] = []
    k = 0
    for i in range(num_blocks):
        take = short_block_len - block_ecc_len + (0 if i < num_short_blocks else 1)
        block = list(data[k:k + take])
        k += len(block)
        ecc = _rs_remainder(block, divisor)
        if i < num_short_blocks:
            block.append(0)
        blocks.append(block + ecc)
    result: list[int] = []
    for i in range(len(blocks[0])):
        for j in range(num_blocks):
            if i != short_block_len - block_ecc_len or j >= num_short_blocks:
                result.append(blocks[j][i])
    if len(result) != raw_codewords:
        raise QrEncodeError("interleaving produced the wrong length")
    return result


def _alignment_pattern_positions(version: int, size: int) -> list[int]:
    if version == 1:
        return []
    num_align = version // 7 + 2
    step = 26 if version == 32 else _ceil_div(version * 4 + 4, num_align * 2 - 2) * 2
    result = [6]
    pos = size - 7
    while len(result) < num_align:
        result.insert(1, pos)
        pos -= step
    return result


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b)


def _draw_matrix(version: int, raw_codewords: list[int], format_bits: int,
                 requested_mask: int | None) -> tuple[list[list[bool]], int]:
    size = version * 4 + 17
    modules = [[False] * size for _ in range(size)]
    is_function = [[False] * size for _ in range(size)]

    def set_function(x: int, y: int, dark: bool) -> None:
        modules[y][x] = dark
        is_function[y][x] = True

    def get_bit(value: int, bit: int) -> bool:
        return ((value >> bit) & 1) != 0

    def draw_format_bits(mask: int) -> None:
        data = format_bits << 3 | mask
        rem = data
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 1335)
        bits = (data << 10 | rem) ^ 21522
        for i in range(6):
            set_function(8, i, get_bit(bits, i))
        set_function(8, 7, get_bit(bits, 6))
        set_function(8, 8, get_bit(bits, 7))
        set_function(7, 8, get_bit(bits, 8))
        for i in range(9, 15):
            set_function(14 - i, 8, get_bit(bits, i))
        for i in range(8):
            set_function(size - 1 - i, 8, get_bit(bits, i))
        for i in range(8, 15):
            set_function(8, size - 15 + i, get_bit(bits, i))
        set_function(8, size - 8, True)

    def draw_finder_pattern(cx: int, cy: int) -> None:
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                dist = max(abs(dx), abs(dy))
                xx = cx + dx
                yy = cy + dy
                if 0 <= xx < size and 0 <= yy < size:
                    set_function(xx, yy, dist != 2 and dist != 4)

    def draw_alignment_pattern(cx: int, cy: int) -> None:
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                set_function(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)

    def draw_function_patterns() -> None:
        for i in range(size):
            set_function(6, i, i % 2 == 0)
            set_function(i, 6, i % 2 == 0)
        draw_finder_pattern(3, 3)
        draw_finder_pattern(size - 4, 3)
        draw_finder_pattern(3, size - 4)
        positions = _alignment_pattern_positions(version, size)
        num_align = len(positions)
        for i in range(num_align):
            for j in range(num_align):
                if not (
                    i == 0 and j == 0
                    or i == 0 and j == num_align - 1
                    or i == num_align - 1 and j == 0
                ):
                    draw_alignment_pattern(positions[i], positions[j])
        draw_format_bits(0)
        if version >= 7:
            rem = version
            for _ in range(12):
                rem = (rem << 1) ^ ((rem >> 11) * 7973)
            bits = version << 12 | rem
            for i in range(18):
                dark = get_bit(bits, i)
                a = size - 11 + i % 3
                b = i // 3
                set_function(a, b, dark)
                set_function(b, a, dark)

    def draw_codewords(data: list[int]) -> None:
        if len(data) != _get_num_raw_data_modules(version) // 8:
            raise QrEncodeError("wrong number of raw codewords")
        i = 0
        right = size - 1
        while right >= 1:
            if right == 6:
                right = 5
            for vert in range(size):
                for j in range(2):
                    x = right - j
                    y = size - 1 - vert if ((right + 1) & 2) == 0 else vert
                    if not is_function[y][x] and i < len(data) * 8:
                        modules[y][x] = get_bit(data[i >> 3], 7 - (i & 7))
                        i += 1
            right -= 2
        if i != len(data) * 8:
            raise QrEncodeError("not all data bits were placed")

    def mask_applies(mask: int, x: int, y: int) -> bool:
        if mask == 0:
            return (x + y) % 2 == 0
        if mask == 1:
            return y % 2 == 0
        if mask == 2:
            return x % 3 == 0
        if mask == 3:
            return (x + y) % 3 == 0
        if mask == 4:
            return (x // 3 + y // 2) % 2 == 0
        if mask == 5:
            return (x * y) % 2 + (x * y) % 3 == 0
        if mask == 6:
            return ((x * y) % 2 + (x * y) % 3) % 2 == 0
        if mask == 7:
            return ((x + y) % 2 + (x * y) % 3) % 2 == 0
        raise QrEncodeError("mask value out of range")

    def apply_mask(mask: int) -> None:
        for y in range(size):
            for x in range(size):
                if not is_function[y][x] and mask_applies(mask, x, y):
                    modules[y][x] = not modules[y][x]

    def finder_penalty_add_history(run_length: int, history: list[int]) -> None:
        if history[0] == 0:
            run_length += size
        history.pop()
        history.insert(0, run_length)

    def finder_penalty_count_patterns(history: list[int]) -> int:
        n = history[1]
        core = (
            n > 0
            and history[2] == n
            and history[3] == n * 3
            and history[4] == n
            and history[5] == n
        )
        return (1 if core and history[0] >= n * 4 and history[6] >= n else 0) + (
            1 if core and history[6] >= n * 4 and history[0] >= n else 0
        )

    def finder_penalty_terminate_and_count(run_color: bool, run_length: int,
                                           history: list[int]) -> int:
        if run_color:
            finder_penalty_add_history(run_length, history)
            run_length = 0
        run_length += size
        finder_penalty_add_history(run_length, history)
        return finder_penalty_count_patterns(history)

    def penalty_score() -> int:
        result = 0
        for y in range(size):
            run_color = False
            run_length = 0
            history = [0] * 7
            for x in range(size):
                if modules[y][x] == run_color:
                    run_length += 1
                    if run_length == 5:
                        result += 3
                    elif run_length > 5:
                        result += 1
                else:
                    finder_penalty_add_history(run_length, history)
                    if not run_color:
                        result += finder_penalty_count_patterns(history) * 40
                    run_color = modules[y][x]
                    run_length = 1
            result += finder_penalty_terminate_and_count(
                run_color, run_length, history
            ) * 40
        for x in range(size):
            run_color = False
            run_length = 0
            history = [0] * 7
            for y in range(size):
                if modules[y][x] == run_color:
                    run_length += 1
                    if run_length == 5:
                        result += 3
                    elif run_length > 5:
                        result += 1
                else:
                    finder_penalty_add_history(run_length, history)
                    if not run_color:
                        result += finder_penalty_count_patterns(history) * 40
                    run_color = modules[y][x]
                    run_length = 1
            result += finder_penalty_terminate_and_count(
                run_color, run_length, history
            ) * 40
        for y in range(size - 1):
            for x in range(size - 1):
                color = modules[y][x]
                if (
                    color == modules[y][x + 1]
                    and color == modules[y + 1][x]
                    and color == modules[y + 1][x + 1]
                ):
                    result += 3
        dark = sum(1 for row in modules for cell in row if cell)
        total = size * size
        k = _ceil_div(abs(dark * 20 - total * 10), total) - 1
        result += k * 10
        return result

    draw_function_patterns()
    draw_codewords(raw_codewords)

    if requested_mask is None:
        best_penalty = 1 << 60
        chosen = 0
        for candidate in range(8):
            apply_mask(candidate)
            draw_format_bits(candidate)
            penalty = penalty_score()
            if penalty < best_penalty:
                chosen = candidate
                best_penalty = penalty
            apply_mask(candidate)
    else:
        chosen = requested_mask
    apply_mask(chosen)
    draw_format_bits(chosen)
    return modules, chosen
