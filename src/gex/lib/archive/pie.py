'''Random-access decryption for Digital Eclipse PIE asset archives.'''

import array
import io
import os
import sys


_UINT32_MASK = 0xFFFFFFFF
_BLOCK_MULTIPLIER = 0xCC9E2D51


def _rotate_left(value, count):
    return ((value << count) | (value >> (32 - count))) & _UINT32_MASK


def _get_key(sum_value, game_key):
    '''Derive the four-byte XOR key for a PIE file offset.'''
    temp = (
        (_rotate_left(sum_value & _UINT32_MASK, 15) * 0x1B873593)
        & _UINT32_MASK
    ) ^ game_key
    temp = (
        (_rotate_left(temp, 13) * 5) - 0x19AB949C
    ) & _UINT32_MASK
    folded = (temp ^ 0x40000) >> 16
    temp = ((temp ^ folded) * 0x85EBCA6B) & _UINT32_MASK
    temp = ((temp ^ (temp >> 13)) * 0xC2B2AE35) & _UINT32_MASK
    return (temp ^ (temp >> 16)) & _UINT32_MASK


def decrypt(contents, offset, game_key):
    '''Decrypt PIE bytes beginning at an arbitrary absolute file offset.'''
    output = bytearray(contents)
    length = len(output)
    position = 0

    # Align the fast word loop when a caller starts in the middle of a word.
    while position < length and ((offset + position) & 3):
        absolute_offset = offset + position
        word_offset = absolute_offset & ~3
        key = _get_key(
            (word_offset * _BLOCK_MULTIPLIER) & _UINT32_MASK,
            game_key
        )
        output[position] ^= (key >> ((absolute_offset & 3) * 8)) & 0xFF
        position += 1

    word_end = position + ((length - position) // 4) * 4
    if position < word_end:
        words = array.array('I')
        words.frombytes(output[position:word_end])
        if sys.byteorder != 'little':
            words.byteswap()

        absolute_offset = offset + position
        for index, value in enumerate(words):
            sum_value = (
                (absolute_offset + index * 4) * _BLOCK_MULTIPLIER
            ) & _UINT32_MASK
            words[index] = value ^ _get_key(sum_value, game_key)

        if sys.byteorder != 'little':
            words.byteswap()
        output[position:word_end] = words.tobytes()
        position = word_end

    while position < length:
        absolute_offset = offset + position
        word_offset = absolute_offset & ~3
        key = _get_key(
            (word_offset * _BLOCK_MULTIPLIER) & _UINT32_MASK,
            game_key
        )
        output[position] ^= (key >> ((absolute_offset & 3) * 8)) & 0xFF
        position += 1

    return bytes(output)


class PieReader(io.RawIOBase):
    '''Seekable file wrapper that decrypts PIE data only as it is read.'''

    def __init__(self, path, game_key):
        super().__init__()
        # The handle intentionally remains open for this reader's lifetime.
        self._file = open(path, 'rb')  # pylint: disable=consider-using-with
        self._size = os.fstat(self._file.fileno()).st_size
        self._game_key = game_key

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self._file.tell()

    def seek(self, offset, whence=io.SEEK_SET):
        return self._file.seek(offset, whence)

    def read(self, size=-1):
        if size is None or size < 0:
            size = self._size - self._file.tell()
        offset = self._file.tell()
        return decrypt(self._file.read(size), offset, self._game_key)

    def readinto(self, buffer):
        offset = self._file.tell()
        encrypted = self._file.read(len(buffer))
        decrypted = decrypt(encrypted, offset, self._game_key)
        buffer[:len(decrypted)] = decrypted
        return len(decrypted)

    def close(self):
        if not self.closed:
            self._file.close()
        super().close()
