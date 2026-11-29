# FPRM repository update: 3D reconstruction and simplified napari review

This update supersedes the earlier tracking reviewer implementation. It introduces a two-stage workflow: reconstruct 3D cells within each timepoint, then link those reconstructed cells across time. Multiple local Cellpose labels may belong to one biological cell. Under-segmentation correction is intentionally not included; users are expected to train/validate Cellpose for their sample.

## New/updated files

### Segmentation

- `prepare_tracking_projections.py` — maximum-intensity Z projection of I images, one per timepoint.
- `segment_tracking_projections.py` — run Cellpose on those projections in the dedicated Cellpose environment.
- `experiment_cell_tracking.py` — automatic Z/T suggestions and territory-seeded 3D reconstruction IDs.
- `review_experiment_cell_ids.py` — simplified napari interface for grouping local labels into 3D cells, then linking 3D cells across time.
- `metadata_distribution_and_cleanup.py` — embeds accepted reconstruction and identity metadata in TIFF tag 65000 and comprehensive JSON.

### Environment

`CondaEnvironment/tracking-review.yaml` pins PyQt6 and `QT_API=pyqt6` to avoid the PyQt5/Qt 5 conflict previously encountered under WSL2.

### Tests

`Tests/test_reconstruction_tracking.py` tests projection generation, territory seeding, multiple local labels per experiment cell, metadata publication, and private sampling aggregation.

Run:

```bash
python -m unittest discover -s Tests -p 'test_reconstruction_tracking.py' -v
```

## Workflow

1. `prepare_tracking_projections.py` in the image-processing environment.
2. `segment_tracking_projections.py` in the Cellpose environment (optional custom model via `--model`).
3. `experiment_cell_tracking.py` in the tracking-review environment, with known `--nt` and `--nz`.
4. `review_experiment_cell_ids.py` in napari; Stage 1 groups 2D labels into 3D cells, Stage 2 links reconstructed cells across T.
5. `metadata_distribution_and_cleanup.py` publishes accepted identity metadata.

See `EXPERIMENT_CELL_TRACKING.md` for detailed instructions and schema.

## Compatibility

The accepted manifest is schema 2.0. `cells` remains a mapping from positive local Cellpose labels to persistent experiment IDs, but duplicate values are now allowed. `reconstruction_ids` separately records timepoint-specific 3D object membership. Existing TIFF masks and image pixels are not modified.

The private `2026_November_FPRM_SNR_sampling_analysis.py` was updated separately to union all local labels assigned to the same experiment ID before calculating measurements. It is not part of the shared repository.
