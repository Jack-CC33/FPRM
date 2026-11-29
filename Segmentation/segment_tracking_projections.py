"""Run Cellpose on per-timepoint maximum-Z projections (Cellpose environment)."""
from pathlib import Path
from importlib.metadata import version
from datetime import datetime, timezone
import argparse, hashlib, json
import numpy as np
import tifffile


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def segment_projection(path, *, model_path=None, gpu=True, diameter=60,
                       flow_threshold=2.0, cellprob_threshold=-2,
                       niter=10000, overwrite=False):
    from cellpose import models
    path = Path(path)
    if not path.name.startswith("FPRM_TrackingProjection_"):
        raise ValueError("Expected FPRM_TrackingProjection_*.tif")
    basename = path.stem.replace("FPRM_TrackingProjection_", "", 1)
    output = path.with_name(f"FPRM_TrackingTerritories_{basename}.tif")
    metadata = path.with_name(f"FPRM_TrackingTerritoriesMetadata_{basename}.json")
    if (output.exists() or metadata.exists()) and not overwrite:
        raise FileExistsError(output)
    image = tifffile.imread(path)
    if image.ndim != 2:
        raise ValueError("Tracking projection must be a single-channel 2D TIFF")
    kwargs = {"gpu": gpu}
    if model_path:
        kwargs["pretrained_model"] = str(Path(model_path).expanduser().resolve())
    model = models.CellposeModel(**kwargs)
    if gpu and not model.gpu:
        raise RuntimeError("GPU requested but Cellpose did not initialize one")
    masks, _, _ = model.eval([image], diameter=diameter,
                             flow_threshold=flow_threshold,
                             cellprob_threshold=cellprob_threshold,
                             niter=niter)
    labels = np.asarray(masks[0])
    if labels.shape != image.shape or labels.dtype.kind not in "iu" or np.any(labels < 0):
        raise ValueError("Invalid projection-territory labels")
    tifffile.imwrite(output, labels.astype(np.uint32), photometric="minisblack")
    model_file = Path(model_path).expanduser().resolve() if model_path else None
    record = {
        "schema_version": "1.0", "projection": path.name,
        "projection_sha256": sha(path), "territory_labels": output.name,
        "territory_sha256": sha(output),
        "model": model_file.name if model_file else "cpsam",
        "model_path": str(model_file) if model_file else None,
        "model_sha256": sha(model_file) if model_file is not None and model_file.is_file() else None,
        "cellpose_version": version("cellpose"), "gpu": bool(gpu),
        "diameter": diameter, "flow_threshold": flow_threshold,
        "cellprob_threshold": cellprob_threshold, "niter": niter,
        "processed_at": datetime.now(timezone.utc).isoformat(),
    }
    metadata.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return output, metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path)
    parser.add_argument("--model", type=Path, help="Optional custom Cellpose model; default CPSAM")
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    folder = args.folder
    if folder is None:
        from tkinter import Tk, filedialog
        root = Tk(); root.withdraw()
        try:
            selected = filedialog.askdirectory(title="Select experiment directory")
        finally:
            root.destroy()
        if not selected:
            return
        folder = Path(selected)
    projections = sorted(folder.glob("FPRM_TrackingProjection_*.tif"))
    if not projections:
        raise FileNotFoundError("No tracking projections. Run prepare_tracking_projections.py first.")
    for path in projections:
        try:
            outputs = segment_projection(path, model_path=args.model, gpu=not args.cpu, overwrite=args.overwrite)
            print(f"Completed {path.name}: {outputs[0].name}")
        except Exception as exc:
            print(f"FAILED {path.name}: {exc}")


if __name__ == "__main__":
    main()
