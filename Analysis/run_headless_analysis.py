"""Launch the headless IJM; extract ROI ZIPs in their original archive order."""
import argparse
import math
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile
import json


def extract_rois(folder, scratch):
    """Do not change source ZIPs or rely on lexical ROI filename ordering."""
    for image in sorted(folder.glob('I_*.tif')):
        b = image.stem[2:]
        archive = folder / f'FPRM_Step2_CellSegmentationOutlines_{b}_rois.zip'
        if not archive.is_file():
            continue  # macro reports missing prerequisites
        dest = scratch / b
        dest.mkdir()
        with zipfile.ZipFile(archive) as z:
            entries = [e for e in z.infolist() if not e.is_dir() and e.filename.lower().endswith('.roi')]
            for i, entry in enumerate(entries):
                data = z.read(entry)
                if not data.startswith(b'Iout'):
                    raise ValueError(f'Invalid ROI: {archive}: {entry.filename}')
                (dest / f'{i:08d}.roi').write_bytes(data)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('--fiji', required=True, type=Path, help='Fiji executable or launcher script')
    p.add_argument('--spvit', type=float)
    p.add_argument('--spfree', type=float)
    p.add_argument('--virtual-display', action='store_true', help='Linux Xvfb fallback; do not use Java headless mode')
    a = p.parse_args()
    folder = a.folder.resolve()
    if not folder.is_dir() or not a.fiji.is_file():
        p.error('Folder or Fiji launcher does not exist')
    if (a.spvit is None) != (a.spfree is None):
        p.error('Supply both standards or neither')
    if a.spvit is None:
        md = json.loads((folder/'metadata.json').read_text(encoding='utf-8-sig'))
        vit, free = float(md['SPvit']), float(md['SPfree'])
    else:
        vit, free = a.spvit, a.spfree
    if not (math.isfinite(vit) and math.isfinite(free) and 0 < vit < free <= 1e30):
        p.error('Invalid calibration standards')
    macro = Path(__file__).with_name('FPRM_HeadlessBatchSingleCellCalculations.ijm')
    with tempfile.TemporaryDirectory(prefix='fprm_rois_') as tmp:
        extract_rois(folder, Path(tmp))
        fields = [str(folder), tmp]
        if a.spvit is not None:
            fields += [str(vit), str(free)]
        if any('\t' in x or '\n' in x for x in fields):
            p.error('Paths cannot contain tabs or newlines')
        command = [str(a.fiji.resolve())]
        if a.virtual_display:
            command = ['xvfb-run', '-a'] + command
        else:
            command += ['--headless']
        # -batch exits at completion; marker catches macro errors even if Fiji returns 0.
        if os.name == 'nt' and a.fiji.suffix.lower() == '.exe':
            command += ['--console']
        command += ['-batch', str(macro), '\t'.join(fields)]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, errors='replace') as proc:
            for line in proc.stdout:
                print(line, end='', flush=True)
            code = proc.wait()
        completed = (Path(tmp)/'complete.txt').is_file()
        if code != 0 or not completed:
            raise SystemExit(f'Fiji did not report successful completion (exit {code}). Inspect the log.')


if __name__ == '__main__':
    main()
