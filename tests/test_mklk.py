'''Tests for Mortal Kombat: Legacy Kollection extraction helpers.'''

import os
import tempfile
import unittest

from gex.lib.tasks.impl.mklk import MortalKombatLegacyKollectionTask


class MortalKombatLegacyKollectionTests(unittest.TestCase):
    '''Tests for collection-specific extraction behavior.'''

    def test_disc_copy_repairs_cue_bin_filename(self):
        '''The output CUE references the collection's actual BIN filename.'''
        disc_name = 'MortalKombatSpecialForces_SLUS00824_SCEA'
        with tempfile.TemporaryDirectory() as input_dir:
            with tempfile.TemporaryDirectory() as output_dir:
                pancake_dir = os.path.join(input_dir, 'pancake')
                os.makedirs(pancake_dir)
                bin_path = os.path.join(pancake_dir, f'{disc_name}.bin')
                cue_path = os.path.join(pancake_dir, f'{disc_name}.cue')
                with open(bin_path, 'wb') as bin_file:
                    bin_file.write(b'test disc image')
                with open(cue_path, 'w', encoding='UTF-8') as cue_file:
                    cue_file.write(
                        'FILE "Mortal Kombat - Special Forces (USA).bin" '
                        'BINARY\n  TRACK 01 MODE2/2352\n'
                    )

                MortalKombatLegacyKollectionTask._extract_discs(  # pylint: disable=protected-access
                    input_dir, output_dir
                )

                with open(
                        os.path.join(output_dir, f'{disc_name}.cue'),
                        'r',
                        encoding='UTF-8'
                ) as output_cue:
                    self.assertIn(
                        f'FILE "{disc_name}.bin" BINARY', output_cue.read()
                    )
                with open(
                        os.path.join(output_dir, f'{disc_name}.bin'), 'rb'
                ) as output_bin:
                    self.assertEqual(output_bin.read(), b'test disc image')


if __name__ == '__main__':
    unittest.main()
