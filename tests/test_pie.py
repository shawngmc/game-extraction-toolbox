'''Tests for the Digital Eclipse PIE reader.'''

import io
import os
import tempfile
import unittest

from gex.lib.archive.pie import decrypt, PieReader


class PieReaderTests(unittest.TestCase):
    '''Regression tests for random-access PIE decryption.'''

    _KEY = 0x41D3AAA6
    _ENCRYPTED = bytes.fromhex(
        '2d555b997e6d0622ac87c2c8cd932f8b8bc01ef2f29875ae'
        'caa8221b74c173865e8fb702463721a0314306911fa1cc23'
        'a22d750d4f67328f2ec09503972d4f15'
    )
    _DECRYPTED = bytes.fromhex(
        '504b03041400000000009c7c825c000000000000000000000000'
        '06000000616e696d732f504b03040a00000000004836f65a8113'
        'bf4dbd050000bd0500001400'
    )

    def test_decrypts_known_mortal_kombat_vector(self):
        '''The Mortal Kombat key decrypts a known archive header.'''
        self.assertEqual(
            decrypt(self._ENCRYPTED, 0, self._KEY), self._DECRYPTED
        )

    def test_decrypts_unaligned_range(self):
        '''Ranges that do not begin on a four-byte boundary are supported.'''
        self.assertEqual(
            decrypt(self._ENCRYPTED[3:61], 3, self._KEY),
            self._DECRYPTED[3:61]
        )

    def test_reader_supports_seek_and_buffering(self):
        '''PieReader implements the seekable interface required by ZipFile.'''
        file_descriptor, path = tempfile.mkstemp()
        try:
            with os.fdopen(file_descriptor, 'wb') as encrypted_file:
                encrypted_file.write(self._ENCRYPTED)
            with PieReader(path, self._KEY) as raw_file:
                with io.BufferedReader(raw_file, buffer_size=16) as reader:
                    reader.seek(11)
                    self.assertEqual(reader.read(37), self._DECRYPTED[11:48])
        finally:
            os.unlink(path)


if __name__ == '__main__':
    unittest.main()
