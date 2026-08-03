'''Implementation of Mortal Kombat: Legacy Kollection.'''

import binascii
from contextlib import ExitStack
import io
import logging
import os
import re
import shutil
import zipfile

from gex.lib.archive.pie import PieReader
from gex.lib.tasks.basetask import BaseTask
from gex.lib.tasks import helpers
from gex.lib.utils.blob import transforms


logger = logging.getLogger('gextoolbox')

_PIE_KEY = 0x41D3AAA6
_ROM_ROOT = 'roms/moo'


class _LooseAssetSource:
    '''Reads files from a previously decrypted loose asset tree.'''

    def __init__(self, root):
        self._root = root

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, name):
        '''Read one archive-style relative asset name.'''
        path = os.path.join(self._root, *name.split('/'))
        with open(path, 'rb') as asset_file:
            return asset_file.read()


class _ZipAssetSource:
    '''Reads assets from either a plaintext ZIP or encrypted PIE archive.'''

    def __init__(self, path, encrypted=False):
        self._path = path
        self._encrypted = encrypted
        self._stack = None
        self._archive = None

    def __enter__(self):
        self._stack = ExitStack()
        if self._encrypted:
            raw_file = self._stack.enter_context(PieReader(self._path, _PIE_KEY))
            archive_file = self._stack.enter_context(
                io.BufferedReader(raw_file, buffer_size=1024 * 1024)
            )
            self._archive = self._stack.enter_context(
                zipfile.ZipFile(archive_file, 'r')
            )
        else:
            self._archive = self._stack.enter_context(
                zipfile.ZipFile(self._path, 'r')
            )
        return self

    def __exit__(self, *exception):
        return self._stack.__exit__(*exception)

    def read(self, name):
        '''Read one asset by its ZIP entry name.'''
        return self._archive.read(name)


def _deinterleave_regions(contents, regions, ways=4, word_size=1):
    files = {}
    for offset, length, filenames in regions:
        region = contents[offset:offset + length]
        chunks = transforms.deinterleave(region, ways, word_size)
        files.update(dict(zip(filenames, chunks)))
    return files


def _split_packed(contents, filenames):
    return dict(zip(filenames, transforms.equal_split(contents, len(filenames))))


class MortalKombatLegacyKollectionTask(BaseTask):
    '''Extracts console images and reconstructs MAME-style arcade sets.'''

    _task_name = 'mklk'
    _title = 'Mortal Kombat: Legacy Kollection'
    _details_markdown = '''
    Extracts the console and handheld ROMs, PlayStation BIN/CUE images, and
    reconstructs MAME-style ZIPs from the collection's packed arcade regions.

    Loose decrypted assets are used when present. Otherwise the task reads
    `assets.zip`, or decrypts only the needed portions of `assets.pie` in place.
    It never creates a temporary copy of the full asset archive.

    The MK1, MK2, and MK3 program ROMs contain Digital Eclipse patches and will
    produce checksum warnings in MAME. The remaining standard arcade ROM data
    matches MAME's documented dumps. WaveNet UMK3 is preserved as an
    investigatory ZIP because upstream MAME does not currently define that set.
    '''
    _default_input_folder = helpers.gen_steam_app_default_folder(
        'Mortal Kombat Legacy Kollection'
    )
    _input_folder_desc = 'Mortal Kombat: Legacy Kollection Steam folder'

    _out_file_notes = {
        '1': ('Digital Eclipse-patched program ROMs do not match the MAME '
              'checksum, although the remaining chips match.'),
        '2': ('WaveNet is preserved from the collection, but is not currently '
              'a supported upstream MAME set.'),
        '3': 'The collection labels this 32X image as an unverified dump.',
        '4': 'The matching BIN file is written beside this CUE file.'
    }
    _out_file_list = [
        {'game': 'Mortal Kombat (Revision 4.0)', 'system': 'Arcade',
         'filename': 'mkr4.zip', 'status': 'playable', 'notes': [1]},
        {'game': 'Mortal Kombat II (Revision 3.1)', 'system': 'Arcade',
         'filename': 'mk2.zip', 'status': 'playable', 'notes': [1]},
        {'game': 'Mortal Kombat 3 (Revision 2.1)', 'system': 'Arcade',
         'filename': 'mk3.zip', 'status': 'playable', 'notes': [1]},
        {'game': 'Ultimate Mortal Kombat 3 (Revision 1.2)', 'system': 'Arcade',
         'filename': 'umk3.zip', 'status': 'good', 'notes': []},
        {'game': 'Ultimate Mortal Kombat 3 WaveNet', 'system': 'Arcade',
         'filename': 'partial_umk3w.zip', 'status': 'partial', 'notes': [2]},
        {'game': 'Mortal Kombat 4 (Revision 3.0)', 'system': 'Arcade',
         'filename': 'mk4.zip', 'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat 4 (Revision 2.1)', 'system': 'Arcade',
         'filename': 'mk4a.zip', 'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat 4 (Revision 1.0)', 'system': 'Arcade',
         'filename': 'mk4b.zip', 'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat', 'system': 'Game Boy',
         'filename': 'Mortal Kombat (USA).gb', 'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat II', 'system': 'Game Boy',
         'filename': 'Mortal Kombat II (USA, Europe).gb', 'status': 'good',
         'notes': []},
        {'game': 'Mortal Kombat Advance', 'system': 'Game Boy Advance',
         'filename': 'Mortal Kombat Advance (USA).gba', 'status': 'good',
         'notes': []},
        {'game': 'Mortal Kombat: Deadly Alliance',
         'system': 'Game Boy Advance',
         'filename': 'Mortal Kombat - Deadly Alliance (USA).gba',
         'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat: Tournament Edition',
         'system': 'Game Boy Advance',
         'filename': 'Mortal Kombat - Tournament Edition (USA).gba',
         'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat', 'system': 'Game Gear',
         'filename': 'Mortal Kombat (World) (v3.3) (Game Gear).gg',
         'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat', 'system': 'Genesis',
         'filename': 'Mortal Kombat (World).md', 'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat II', 'system': 'Genesis',
         'filename': 'Mortal Kombat II (World).md', 'status': 'good',
         'notes': []},
        {'game': 'Mortal Kombat 3', 'system': 'Genesis',
         'filename': 'Mortal Kombat 3 (USA).md', 'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat II', 'system': '32X',
         'filename': 'Mortal Kombat II (World) (32X).32x',
         'status': 'playable', 'notes': [3]},
        {'game': 'Mortal Kombat', 'system': 'SNES',
         'filename': 'Mortal Kombat (USA).sfc', 'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat II', 'system': 'SNES',
         'filename': 'Mortal Kombat II (USA).sfc', 'status': 'good', 'notes': []},
        {'game': 'Mortal Kombat 3', 'system': 'SNES',
         'filename': 'Mortal Kombat 3 (USA).sfc', 'status': 'good', 'notes': []},
        {'game': 'Ultimate Mortal Kombat 3', 'system': 'SNES',
         'filename': 'Ultimate Mortal Kombat 3 (USA).sfc', 'status': 'good',
         'notes': []},
        {'game': 'Mortal Kombat Trilogy', 'system': 'PlayStation',
         'filename': 'MortalKombatTrilogy_SLUS00330_SCEA.cue',
         'status': 'good', 'notes': [4]},
        {'game': 'Mortal Kombat Mythologies: Sub-Zero',
         'system': 'PlayStation',
         'filename': 'MortalKombatMythologies_SLUS00476_SCEA.cue',
         'status': 'good', 'notes': [4]},
        {'game': 'Mortal Kombat: Special Forces', 'system': 'PlayStation',
         'filename': 'MortalKombatSpecialForces_SLUS00824_SCEA.cue',
         'status': 'good', 'notes': [4]}
    ]

    _prop_info = {
        'include-partials': {
            'description': 'Include the unsupported WaveNet investigatory ZIP',
            'default': False,
            'type': 'Boolean'
        },
        'include-disc-images': {
            'description': 'Copy the large PlayStation BIN/CUE images',
            'default': True,
            'type': 'Boolean'
        }
    }

    _console_files = [
        ('roms/gb/gb_mk1_us.gb', 'Mortal Kombat (USA).gb'),
        ('roms/gb/gb_mk2_us.gb', 'Mortal Kombat II (USA, Europe).gb'),
        ('roms/gba/gba_mk_advance_us.gba',
         'Mortal Kombat Advance (USA).gba'),
        ('roms/gba/gba_mk_deadly_alliance_us.gba',
         'Mortal Kombat - Deadly Alliance (USA).gba'),
        ('roms/gba/gba_mk_tournament_edition_us.gba',
         'Mortal Kombat - Tournament Edition (USA).gba'),
        (f'{_ROM_ROOT}/Sega/GameGear/Mortal Kombat (JUE) (V3.3).gg',
         'Mortal Kombat (World) (v3.3) (Game Gear).gg'),
        (f'{_ROM_ROOT}/Sega/Genesis/Mortal Kombat.md',
         'Mortal Kombat (World).md'),
        (f'{_ROM_ROOT}/Sega/Genesis/Mortal Kombat II.md',
         'Mortal Kombat II (World).md'),
        (f'{_ROM_ROOT}/Sega/Genesis/Mortal Kombat 3.md',
         'Mortal Kombat 3 (USA).md'),
        (f'{_ROM_ROOT}/Sega/32X/'
         'Mortal Kombat II (32X) (W) (Jan 1995) [_].32x',
         'Mortal Kombat II (World) (32X).32x'),
        ('roms/snes/snes_mk1_us.sfc', 'Mortal Kombat (USA).sfc'),
        ('roms/snes/snes_mk2_us.sfc', 'Mortal Kombat II (USA).sfc'),
        ('roms/snes/snes_mk3_us.sfc', 'Mortal Kombat 3 (USA).sfc'),
        ('roms/snes/snes_umk3_us.sfc',
         'Ultimate Mortal Kombat 3 (USA).sfc')
    ]

    _known_asset_crcs = {
        'roms/gb/gb_mk1_us.gb': '64F5460C',
        'roms/gb/gb_mk2_us.gb': 'BFAEADD0',
        'roms/gba/gba_mk_advance_us.gba': 'DD4EF83E',
        'roms/gba/gba_mk_deadly_alliance_us.gba':
            ('CE879A50', '8C9250C6'),
        'roms/gba/gba_mk_tournament_edition_us.gba':
            ('B6C68BA2', '43B23149'),
        f'{_ROM_ROOT}/Sega/GameGear/Mortal Kombat (JUE) (V3.3).gg':
            'DBFF0461',
        f'{_ROM_ROOT}/Sega/Genesis/Mortal Kombat.md': '9872FA39',
        f'{_ROM_ROOT}/Sega/Genesis/Mortal Kombat II.md': 'A9E013D8',
        f'{_ROM_ROOT}/Sega/Genesis/Mortal Kombat 3.md': 'D1FD0BDD',
        f'{_ROM_ROOT}/Sega/32X/'
        'Mortal Kombat II (32X) (W) (Jan 1995) [_].32x': '623FA113',
        'roms/snes/snes_mk1_us.sfc': 'E1011155',
        'roms/snes/snes_mk2_us.sfc': 'FAD1EE5B',
        'roms/snes/snes_mk3_us.sfc': '00A34603',
        'roms/snes/snes_umk3_us.sfc': ('02B6B0F2', '969EE935')
    }

    def get_out_file_info(self):
        return {
            'files': self._out_file_list,
            'notes': self._out_file_notes
        }

    @staticmethod
    def _prop_enabled(value):
        if isinstance(value, str):
            return value.lower() in ('1', 'true', 'yes', 'on')
        return bool(value)

    @staticmethod
    def _open_asset_source(in_dir):
        loose_assets = os.path.join(in_dir, 'assets')
        sentinel = os.path.join(loose_assets, 'roms', 'gb', 'gb_mk1_us.gb')
        zip_path = os.path.join(in_dir, 'assets.zip')
        pie_path = os.path.join(in_dir, 'assets.pie')

        # Steam updates may leave a user-created decrypted copy beside a newer
        # PIE. Pick the newest source so stale loose assets do not win merely
        # because they are faster to read.
        candidates = []
        if os.path.isfile(sentinel):
            candidates.append((
                os.path.getmtime(loose_assets),
                'loose',
                loose_assets
            ))
        if os.path.isfile(zip_path) and zipfile.is_zipfile(zip_path):
            candidates.append((os.path.getmtime(zip_path), 'zip', zip_path))
        if os.path.isfile(pie_path):
            candidates.append((os.path.getmtime(pie_path), 'pie', pie_path))

        if not candidates:
            raise FileNotFoundError(
                'Could not find loose assets, assets.zip, or assets.pie'
            )

        _, source_type, source_path = max(candidates, key=lambda item: item[0])
        if source_type == 'loose':
            logger.info('Reading loose assets from %s', source_path)
            return _LooseAssetSource(source_path)
        if source_type == 'zip':
            logger.info('Reading assets directly from %s', zip_path)
            return _ZipAssetSource(zip_path)
        logger.info('Reading and decrypting assets directly from %s', pie_path)
        return _ZipAssetSource(pie_path, encrypted=True)

    def _read_asset(self, source, name):
        contents = source.read(name)
        expected_crcs = self._known_asset_crcs.get(name)
        if expected_crcs:
            if isinstance(expected_crcs, str):
                expected_crcs = (expected_crcs,)
            actual_crc = f'{binascii.crc32(contents) & 0xFFFFFFFF:08X}'
            if actual_crc not in expected_crcs:
                logger.warning(
                    'Unrecognized version of %s (expected CRC %s, found %s)',
                    name, ' or '.join(expected_crcs), actual_crc
                )
        return contents

    @staticmethod
    def _write(out_dir, filename, contents):
        logger.info('Writing %s', filename)
        with open(os.path.join(out_dir, filename), 'wb') as output_file:
            output_file.write(contents)

    def execute(self, in_dir, out_dir):
        with self._open_asset_source(in_dir) as source:
            self._extract_arcade(source, out_dir)
            self._extract_consoles(source, out_dir)

        if self._prop_enabled(self._props.get('include-disc-images')):
            self._extract_discs(in_dir, out_dir)

        logger.info('Processing complete.')

    def _extract_consoles(self, source, out_dir):
        for asset_name, filename in self._console_files:
            contents = self._read_asset(source, asset_name)
            self._write(out_dir, filename, contents)

    def _extract_arcade(self, source, out_dir):
        arcade_handlers = [
            ('mkr4.zip', self._build_mk1),
            ('mk2.zip', self._build_mk2),
            ('mk3.zip', self._build_mk3),
            ('umk3.zip', self._build_umk3),
            ('mk4.zip', lambda src: self._build_mk4(src, 'mk4')),
            ('mk4a.zip', lambda src: self._build_mk4(src, 'mk4a')),
            ('mk4b.zip', lambda src: self._build_mk4(src, 'mk4b'))
        ]
        for filename, handler in arcade_handlers:
            logger.info('Reconstructing %s', filename)
            self._write(out_dir, filename, handler(source))

        if self._prop_enabled(self._props.get('include-partials')):
            logger.info('Preserving the unsupported WaveNet set')
            self._write(
                out_dir, 'partial_umk3w.zip', self._build_umk3(source, True)
            )

    def _build_mk1(self, source):
        root = f'{_ROM_ROOT}/Midway/MortalKombat_T'
        files = {}
        maincpu = self._read_asset(source, f'{root}/mkr4.maincpu')
        files.update(dict(zip([
            'l4_mortal_kombat_t-unit_uj12_game_rom.uj12',
            'l4_mortal_kombat_t-unit_ug12_game_rom.ug12'
        ], transforms.deinterleave(maincpu, 2, 1))))

        files['sl1_mortal_kombat_u3_sound_rom.u3'] = self._read_asset(
            source, f'{root}/mk.adpcm_cpu'
        )
        adpcm = self._read_asset(source, f'{root}/mk.adpcm_oki')
        files['sl1_mortal_kombat_u12_sound_rom.u12'] = adpcm[0:0x40000]
        files['sl1_mortal_kombat_u13_sound_rom.u13'] = adpcm[0x80000:0xC0000]

        gfx = self._read_asset(source, f'{root}/mk.gfxrom')
        gfx_names = [
            ['l1_mortal_kombat_t-unit_ug14_game_rom.ug14',
             'l1_mortal_kombat_t-unit_uj14_game_rom.uj14',
             'l1_mortal_kombat_t-unit_ug19_game_rom.ug19',
             'l1_mortal_kombat_t-unit_uj19_game_rom.uj19'],
            ['l1_mortal_kombat_t-unit_ug16_game_rom.ug16',
             'l1_mortal_kombat_t-unit_uj16_game_rom.uj16',
             'l1_mortal_kombat_t-unit_ug20_game_rom.ug20',
             'l1_mortal_kombat_t-unit_uj20_game_rom.uj20'],
            ['l1_mortal_kombat_t-unit_ug17_game_rom.ug17',
             'l1_mortal_kombat_t-unit_uj17_game_rom.uj17',
             'l1_mortal_kombat_t-unit_ug22_game_rom.ug22',
             'l1_mortal_kombat_t-unit_uj22_game_rom.uj22']
        ]
        regions = [
            (index * 0x200000, 0x200000, names)
            for index, names in enumerate(gfx_names)
        ]
        files.update(_deinterleave_regions(gfx, regions))
        return helpers.build_zip(files)

    def _build_mk2(self, source):
        root = f'{_ROM_ROOT}/Midway/MortalKombat2'
        files = {}
        maincpu = self._read_asset(source, f'{root}/mk2.maincpu')
        files.update(dict(zip([
            'l3.1_mortal_kombat_ii_game_rom_uj12.uj12',
            'l3.1_mortal_kombat_ii_game_rom_ug12.ug12'
        ], transforms.deinterleave(maincpu, 2, 1))))

        dcs_names = [
            f'l1_mortal_kombat_ii_sound_rom_u{index}.u{index}'
            for index in range(2, 8)
        ]
        files.update(_split_packed(
            self._read_asset(source, f'{root}/mk2.dcs.packed'), dcs_names
        ))

        gfx = self._read_asset(source, f'{root}/mk2.gfxrom')
        sockets = [('ug14', 'uj14', 'ug19', 'uj19'),
                   ('ug16', 'uj16', 'ug20', 'uj20'),
                   ('ug17', 'uj17', 'ug22', 'uj22')]
        regions = []
        for index, bank in enumerate(sockets):
            names = [f'l1_mortal_kombat_ii_game_rom_{name}.{name}'
                     for name in bank]
            regions.append((index * 0x400000, 0x400000, names))
        files.update(_deinterleave_regions(gfx, regions))
        return helpers.build_zip(files)

    def _build_mk3(self, source):
        root = f'{_ROM_ROOT}/Midway/MortalKombat3'
        files = {}
        maincpu = self._read_asset(source, f'{root}/mk3.maincpu')
        files.update(dict(zip(
            ['mk321u54.bin', 'mk321u63.bin'],
            transforms.deinterleave(maincpu, 2, 1)
        )))
        dcs_names = [
            f'l1_mortal_kombat_3_u{index}_music_spch.u{index}'
            for index in range(2, 6)
        ]
        files.update(_split_packed(
            self._read_asset(source, f'{root}/mk3.dcs.packed'), dcs_names
        ))
        gfx = self._read_asset(source, f'{root}/mk3.gfxrom')
        banks = [(133, 132, 131, 130), (129, 128, 127, 126),
                 (125, 124, 123, 122), (121, 120, 119, 118),
                 (117, 116, 115, 114)]
        regions = []
        for index, bank in enumerate(banks):
            names = [f'l1_mortal_kombat_3_u{socket}_game_rom.u{socket}'
                     for socket in bank]
            length = 0x200000 if index == 4 else 0x400000
            regions.append((index * 0x400000, length, names))
        files.update(_deinterleave_regions(gfx, regions))
        return helpers.build_zip(files)

    def _build_umk3(self, source, wavenet=False):
        root = f'{_ROM_ROOT}/Midway/UltimateMortalKombat3'
        files = {}
        maincpu_name = 'umk3w.maincpu' if wavenet else 'umk3.maincpu'
        cpu_names = (
            ['umk3w_u54.bin', 'umk3w_u63.bin'] if wavenet else
            ['l1.2_mortal_kombat_3_u54_ultimate.u54',
             'l1.2_mortal_kombat_3_u63_ultimate.u63']
        )
        files.update(dict(zip(
            cpu_names,
            transforms.deinterleave(
                self._read_asset(source, f'{root}/{maincpu_name}'), 2, 1
            )
        )))
        dcs_names = ['l2.0_mortal_kombat_3_u2_ultimate.u2'] + [
            f'l1_mortal_kombat_3_u{index}_music_spch.u{index}'
            for index in range(3, 6)
        ]
        files.update(_split_packed(
            self._read_asset(source, f'{root}/umk3.dcs.packed'), dcs_names
        ))
        files['463_mk3_ultimate.u64'] = self._read_asset(
            source, f'{root}/umk3.serial_security_pic'
        )
        if wavenet:
            files['umk3w.nv'] = self._read_asset(
                source, f'{root}/UltimateMortalKombat3_umk3w.nv'
            )

        gfx = self._read_asset(source, f'{root}/umk3.gfxrom')
        regions = []
        for index, bank in enumerate([
                (133, 132, 131, 130), (129, 128, 127, 126),
                (125, 124, 123, 122)]):
            names = [f'l1_mortal_kombat_3_u{socket}_game_rom.u{socket}'
                     for socket in bank]
            regions.append((index * 0x400000, 0x400000, names))
        for offset, bank in [
                (0xC00000, (121, 120, 119, 118)),
                (0x1400000, (113, 112, 111, 110))]:
            prefix = 'umk' if not wavenet else 'umk3w'
            names = [f'{prefix}-u{socket}.bin' for socket in bank]
            regions.append((offset, 0x400000, names))
        files.update(_deinterleave_regions(gfx, regions))
        return helpers.build_zip(files)

    def _build_mk4(self, source, revision):
        root = f'{_ROM_ROOT}/Midway/MortalKombat4'
        files = {}
        dcs_asset = 'mk4b.dcs' if revision == 'mk4b' else 'mk4.dcs'
        dcs = self._read_asset(source, f'{root}/{dcs_asset}')
        dcs_prefix = 'mk4_l1' if revision == 'mk4b' else 'mk4_l2'
        dcs_names = [f'{dcs_prefix}.u2', f'{dcs_prefix}.u3',
                     'mk4_l1.u4', 'mk4_l1.u5']
        for (offset, length), name in zip(
                [(0, 0x200000), (0x400000, 0x400000),
                 (0x800000, 0x400000), (0xC00000, 0x400000)],
                dcs_names):
            files[name] = dcs[offset:offset + length:2]
        files['461_mortal_k_4_25_u76.u76'] = self._read_asset(
            source, f'{root}/mk4.pic'
        )

        user_data = self._read_asset(source, f'{root}/{revision}.user1')
        if revision == 'mk4':
            banks = [('mk4_l3.u10', 'mk4_l3.u11'),
                     ('mk4_l2.u12', 'mk4_l2.u13'),
                     ('mk4_l2.u14', 'mk4_l2.u15'),
                     ('mk4_l2.u16', 'mk4_l2.u17')]
        elif revision == 'mk4a':
            banks = [('mk4_l2.1.u10', 'mk4_l2.1.u11'),
                     ('mk4_l2.u12', 'mk4_l2.u13'),
                     ('mk4_l2.u14', 'mk4_l2.u15'),
                     ('mk4_l2.u16', 'mk4_l2.u17')]
        else:
            banks = [('mk4_l1.u10', 'mk4_l1.u11'),
                     ('mk4_l1.u12', 'mk4_l1.u13'),
                     ('mk4_l1.u14', 'mk4_l1.u15')]
        regions = [
            (index * 0x400000, 0x400000, names)
            for index, names in enumerate(banks)
        ]
        files.update(_deinterleave_regions(
            user_data, regions, ways=2, word_size=2
        ))
        return helpers.build_zip(files)

    @staticmethod
    def _extract_discs(in_dir, out_dir):
        pancake_dir = os.path.join(in_dir, 'pancake')
        disc_names = [
            'MortalKombatTrilogy_SLUS00330_SCEA',
            'MortalKombatMythologies_SLUS00476_SCEA',
            'MortalKombatSpecialForces_SLUS00824_SCEA'
        ]
        for disc_name in disc_names:
            cue_path = os.path.join(pancake_dir, f'{disc_name}.cue')
            bin_path = os.path.join(pancake_dir, f'{disc_name}.bin')
            if not os.path.isfile(cue_path) or not os.path.isfile(bin_path):
                logger.warning('Skipping missing PlayStation image %s', disc_name)
                continue

            bin_filename = os.path.basename(bin_path)
            logger.info('Copying %s', bin_filename)
            with open(bin_path, 'rb') as source_file:
                with open(os.path.join(out_dir, bin_filename), 'wb') as dest_file:
                    shutil.copyfileobj(source_file, dest_file, 1024 * 1024)

            # Some shipped CUEs refer to a retail-style BIN filename rather
            # than the filename included in the collection. Repair that link
            # in the extracted copy while leaving track metadata untouched.
            with open(cue_path, 'r', encoding='UTF-8-sig') as cue_file:
                cue_contents = cue_file.read()
            cue_contents = re.sub(
                r'(?im)^FILE\s+"[^"]+"\s+BINARY\s*$',
                f'FILE "{bin_filename}" BINARY',
                cue_contents,
                count=1
            )
            cue_filename = os.path.basename(cue_path)
            logger.info('Writing %s', cue_filename)
            with open(
                    os.path.join(out_dir, cue_filename),
                    'w',
                    encoding='UTF-8',
                    newline=''
            ) as dest_file:
                dest_file.write(cue_contents)
