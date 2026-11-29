# FPRM 3D cell reconstruction and temporal tracking

This workflow is deliberately split into two human-reviewed tasks:

1. **Reconstruct a biological 3D cell within one timepoint.** One cell may correspond to multiple disconnected 2D Cellpose labels, including multiple labels in the same Z plane.
2. **Link reconstructed 3D cells across timepoints.** The user assigns reconstructed objects to persistent `Experiment_Cell_ID` values.

Under-segmentation correction is intentionally out of scope. The workflow assumes users train/validate Cellpose for their sample and correct over-segmentation by grouping multiple local labels. It does not split one Cellpose label into two biological cells.

## 1. Create maximum-intensity Z projections

Run in the general image-processing environment:

```bash
python Segmentation/prepare_tracking_projections.py /path/to/experiment
```

For each dataset/FOV and timepoint, the script creates:

- `FPRM_TrackingProjection_<dataset>_tN[_roiR].tif`
- `FPRM_TrackingProjectionMetadata_<dataset>_tN[_roiR].json`

These are maximum-intensity projections of the original I images over Z. Source images are never changed.

## 2. Segment projection territories with Cellpose

Run in the dedicated Cellpose environment:

```bash
python Segmentation/segment_tracking_projections.py /path/to/experiment
```

Use `--model /path/to/custom_model` for a trained model, or omit it for the installed CPSAM default. Add `--cpu` if GPU inference is unavailable. Outputs are `FPRM_TrackingTerritories_...tif` and matching metadata JSON files.

Projection territories are guidance, not ground truth. A 2D maximum projection can merge cells that overlap in XY but occupy different Z positions. The reviewer therefore allows individual labels to be regrouped manually.

## 3. Generate automatic tracking proposals

Run in the tracking-review environment:

```bash
python Segmentation/experiment_cell_tracking.py /path/to/experiment --nt 10 --nz 14
```

Set `--nt` and `--nz` to the known acquisition grid. The script proposes Z/T links and seeds 3D reconstruction groups from the projection territories. Where a label does not overlap a territory sufficiently, it falls back to the original Z/T proposal or an ungrouped local label.

The defaults for displacement gates and territory overlap are heuristics. Review all uncertain matches and any biologically implausible trajectories.

## 4. Review in napari

```bash
python Segmentation/review_experiment_cell_ids.py /path/to/experiment
```

The interface has two modes.

### Stage 1: Reconstruct 3D cells within T

- Navigate the main `T,Z,Y,X` viewer.
- Click a local Cellpose label.
- Start a reconstructed 3D cell and add selected labels from any Z plane.
- `Group selected projection territory` adds every local label in the current timepoint that overlaps the selected MIP territory.
- Labels may be grouped even when disconnected in the same Z plane.
- Finish the reconstructed object and repeat.

The docked projection panel displays the current timepoint's I maximum projection, territory boundaries and local-label centroids.

### Stage 2: Link reconstructed cells across T

- Select any local label belonging to a reconstructed object.
- Start a new persistent experiment ID, or use the automatic track suggestion.
- Navigate to another timepoint and add its corresponding reconstructed object to the active track.
- Finish the track and repeat.

A reconstructed object represents all local labels assigned to it across Z at one timepoint. Assigning that object to an experiment ID updates all its local labels. Multiple reconstructed objects may be assigned to one track when they represent disconnected portions of the same biological cell.

In Stage 1, use **Accept reconstruction (current T)** after every present local Cellpose label in every Z frame at that timepoint has a reconstructed 3D-cell assignment. A persistent experiment ID is deliberately NOT required at this stage. The interface displays each selected label's current reconstruction assignment, proposed experiment ID, and projection territory. An outline overlay distinguishes unassigned labels (orange), the active 3D cell (green), other reconstructed cells (blue), the active track (magenta), other tracks (purple), and the currently selected label (white).

In Stage 2, use **Accept tracking (current T)** only after every reconstructed object at that timepoint has one consistent persistent Experiment_Cell_ID. If an object is missing a track, the warning identifies its object ID, local labels and Z positions, current assignments, and the corrective action. Missing or failed frames must be explicitly recorded as missing/excluded with a reason. `Finalize all FOVs` validates and writes `experiment_cell_ids.json`.

## 5. Metadata schema 2.0

Each frame contains two mappings:

- `reconstruction_ids`: local Cellpose label -> timepoint-specific reconstructed 3D object ID.
- `cells`: local Cellpose label -> persistent `Experiment_Cell_ID`.

**Multiple local labels may map to the same reconstruction ID and/or experiment cell ID within one frame.** This is intentional and represents disconnected 2D regions of one biological cell.

`object_tracks` maps reconstructed object IDs to persistent experiment IDs. `territory_ids` records the MIP territory that seeded each label's reconstruction proposal. Existing local Cellpose label images and compartment masks are never edited.

Schema 2.0 remains compatible with the original image and ROI filenames. The private sampling analysis script supplied with this update accepts both schema 1.0 and 2.0, but groups all local labels assigned to one experiment cell ID before measuring P/S and relative free NADH.

## 6. Metadata distribution

After acceptance:

```bash
python Segmentation/metadata_distribution_and_cleanup.py /path/to/experiment
```

The accepted manifest, frame-specific reconstruction mapping, persistent IDs, territory provenance and lineage are embedded in private TIFF tag 65000 and the comprehensive metadata JSON. Publication remains non-destructive.

## 7. Environment

The tracking reviewer environment pins `QT_API=pyqt6` and installs `pyqt6>=6.7.0`. Recreate/update it with:

```bash
conda env update -f CondaEnvironment/tracking-review.yaml --prune
```

The napari GUI requires a working desktop/WSLg display. The algorithm, manifest validation and TIFF publication can be tested headlessly, but the GUI itself must be exercised in the user's WSL2/Qt desktop session.

## Limitations

- Projection territories are 2D guidance and can merge cells that overlap in XY but are distinct in Z.
- The algorithm does not split under-segmented Cellpose labels.
- Automated tracking proposals are not biological truth; human acceptance is required.
- Registration is for correspondence only; quantitative P/S pixels are never resampled.
- True tracking accuracy must be assessed on the complete acquisition, especially where cells migrate, divide, lift off or leave the field of view.
