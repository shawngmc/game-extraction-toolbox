"""Implementation of activisionanthology: Activision Anthology

Developed against the PS2 version, but should work with other
non-Remix versions of the compilation. The Activision Anthology
Remix Edition applies Tiny Encryption Algorithm (TEA) to its RPF
contents and is NOT supported by this task.

Each game on the disc is stored as an RPF resource pack containing:
    - cover.gif: front cover art
    - manual.htm: HTML instruction manual
    - rom.bin: Atari 2600 ROM (may be overdumped/padded)
    - box1.gif, box2.gif: box art scans
    - rom.vis: emulator visualization metadata
    - image001.gif .. imageNNN.gif: screenshots
"""

import glob
import logging
import os

from gex.lib.archive import rpf
from gex.lib.tasks.basetask import BaseTask

logger = logging.getLogger("gextoolbox")


def _detect_overdump(data):
    """Check if data is a smaller block repeated to fill the size.

    Returns the base block size if an overdump is detected, or None.
    For example, a 4096-byte ROM repeated 4 times in 16384 bytes
    would return 4096.

    Checks ÷4 before ÷2 so that quadrupled ROMs are caught in one
    pass, but does not check ÷8 to avoid stripping Atari 2600
    hardware mirroring (2K ROMs in 4K chips).
    """
    size = len(data)
    for divisor in [4, 2]:
        if size % divisor != 0:
            continue
        block_size = size // divisor
        block = data[:block_size]
        if all(
            data[i * block_size : (i + 1) * block_size] == block
            for i in range(1, divisor)
        ):
            return block_size
    return None


class ActivisionAnthologyTask(BaseTask):
    """Implements activisionanthology: Activision Anthology"""

    _task_name = "activisionanthology"
    _title = "Activision Anthology"
    _details_markdown = """
Extracts all contents from RPF resource packs found on the
Activision Anthology disc.

Developed against the PS2 version, but should work with other
non-Remix versions. Each RPF contains a ROM, cover art, manual,
box art, and screenshots. All files are extracted into a
subdirectory named after the RPF file.

The Remix Edition uses TEA encryption and is not supported.
    """
    _default_input_folder = "."
    _input_folder_desc = "Extracted disc filesystem root"

    def get_out_file_info(self):
        """Return a list of output files"""
        return {
            "files": self._metadata["out"]["files"],
            "notes": self._metadata["out"].get("notes", {}),
        }

    def execute(self, in_dir, out_dir):
        rpf_files = sorted(glob.glob(os.path.join(in_dir, "CLASSICS", "RPF*", "*.RPF")))

        if not rpf_files:
            logger.warning("No RPF files found in CLASSICS/RPF*/ subdirectories")
            return

        logger.info(f"Found {len(rpf_files)} RPF files")

        for rpf_path in rpf_files:
            rpf_name = os.path.splitext(os.path.basename(rpf_path))[0]
            logger.info(f"Processing {rpf_name}...")

            with open(rpf_path, "rb") as f:
                rpf_data = f.read()

            entries = rpf.extract(rpf_data)
            game_dir = os.path.join(out_dir, rpf_name)
            os.makedirs(game_dir, exist_ok=True)

            for filename, entry in entries.items():
                contents = entry["contents"]

                if filename == "rom.bin":
                    base_size = _detect_overdump(contents)
                    if base_size is not None:
                        logger.warning(
                            f"{rpf_name}/rom.bin: overdump detected — "
                            f"{len(contents)} bytes is {len(contents) // base_size}x "
                            f"repetition of {base_size} bytes, emitting base block"
                        )
                        contents = contents[:base_size]

                out_path = os.path.join(game_dir, filename)
                with open(out_path, "wb") as f:
                    f.write(contents)

        logger.info("Processing complete.")
