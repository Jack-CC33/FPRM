"""Create per-timepoint maximum-intensity Z projections for cell-territory guidance."""
from pathlib import Path
import argparse, hashlib, json, re
from datetime import datetime, timezone
import numpy as np
import tifffile

PAT = re.compile(r"I_(.+)_t(\d+)_z(\d+)(?:_roi(\d+))?\.tiff?$", re.I)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def prepare(folder: Path, overwrite=False):
    folder = Path(folder)
    groups = {}
    for path in sorted(folder.glob("I_*.tif*")):
        match = PAT.fullmatch(path.name)
        if not match:
            continue
        dataset, t, z, roi = match.groups()
        key = (dataset, None if roi is None else int(roi), int(t))
        groups.setdefault(key, {})[int(z)] = path
    if not groups:
        raise ValueError("No I_<dataset>_tN_zN[_roiN].tif images found")

    outputs = []
    for (dataset, roi, t), planes in sorted(groups.items()):
        arrays = [tifffile.imread(planes[z]) for z in sorted(planes)]
        if any(a.ndim != 2 or a.shape != arrays[0].shape for a in arrays):
            raise ValueError(f"Inconsistent planes for {dataset}, t={t}")
        projection = np.maximum.reduce(arrays)
        suffix = "" if roi is None else f"_roi{roi}"
        name = f"FPRM_TrackingProjection_{dataset}_t{t}{suffix}.tif"
        out = folder / name
        meta = folder / f"FPRM_TrackingProjectionMetadata_{dataset}_t{t}{suffix}.json"
        if (out.exists() or meta.exists()) and not overwrite:
            raise FileExistsError(f"Output exists: {out} or {meta}")
        tifffile.imwrite(out, projection, photometric="minisblack")
        record = {
            "schema_version": "1.0",
            "dataset": dataset,
            "roi": roi,
            "timepoint": t,
            "projection": "maximum_intensity_over_Z",
            "source_planes": [planes[z].name for z in sorted(planes)],
            "source_sha256": {planes[z].name: sha(planes[z]) for z in sorted(planes)},
            "output": out.name,
            "output_sha256": sha(out),
            "processed_at": datetime.now(timezone.utc).isoformat(),
        }
        meta.write_text(json.dumps(record, indent=2), encoding="utf-8")
        outputs.append((out, meta))
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    folder = args.folder
    if folder is None:
        from tkinter import Tk, filedialog
        root = Tk(); root.withdraw()
        try:
            selected = filedialog.askdirectory(title="Select FPRM experiment directory")
        finally:
            root.destroy()
        if not selected:
            return
        folder = Path(selected)
    outputs = prepare(folder, args.overwrite)
    print(f"Created {len(outputs)} tracking projections in {folder}")


if __name__ == "__main__":
    main()
