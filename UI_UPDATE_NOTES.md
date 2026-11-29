# Tracking reviewer UI update

This is a merge overlay for the current FPRM reconstruction/tracking repository.

Replace:
- `Segmentation/review_experiment_cell_ids.py`
- `Tests/test_reconstruction_tracking.py`
- `EXPERIMENT_CELL_TRACKING.md`
- `README.md`

## Changes

1. Stage 1 acceptance now validates only that every present Cellpose label has a 3D reconstruction assignment. It does not require an Experiment_Cell_ID.
2. Stage 2 has separate acceptance and validates that every reconstructed object and all its member labels have one consistent Experiment_Cell_ID.
3. The selected-label status explicitly shows the local label, reconstruction assignment, proposed Experiment_Cell_ID, and projection territory.
4. A categorical outline layer distinguishes unassigned labels (orange), active 3D cell (green), other reconstructed cells (blue), active track (magenta), other tracks (purple), and the selected label (white).
5. Frame status summarizes local labels, assigned/unassigned labels, reconstructed objects, and objects without persistent IDs.
6. Error messages identify the affected object, its labels and Z positions, existing assignments, missing assignments, and the corrective Stage 2 action.
7. Qt button callbacks explicitly discard the `clicked(bool)` argument.

## Why the previous error occurred

The old `mark_timepoint()` function combined Stage 1 and Stage 2 validation. While the UI was in Stage 1, it required every reconstructed object to already have a persistent Experiment_Cell_ID. That is a workflow-order bug: reconstruction should be accepted before temporal tracking. The new code separates `mark_reconstruction_timepoint()` and `mark_tracking_timepoint()`.

## Validation

Run from repository root:

```bash
python -m unittest discover -s Tests -v
```

The automated tests cover Stage 1 acceptance without track IDs, Stage 1 rejection of unassigned local labels, Stage 2 track consistency, projection territory seeding, and metadata publication. The napari/Qt GUI still requires a desktop runtime test.
