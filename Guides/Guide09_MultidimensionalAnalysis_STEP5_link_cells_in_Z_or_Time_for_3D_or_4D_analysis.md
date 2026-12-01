# Reconstructing and tracking cells in Z and time
*FPRM workflow | Step 5: From local 2D cell labels to reviewed biological cell identities*

## 1. Prepare projection territories and tracking proposals
Use the original experiment directory with I images and complete Step 2 labels/metadata. Keep the original filenames. The proposal scripts expect explicit `_tN_zN` suffixes; for acquisitions with a singleton axis, verify naming support before running. Use the known acquisition grid, including any missing planes. From the repository root:

```bash
conda activate mito-segmentation
python Segmentation/prepare_tracking_projections.py "/path/to/experiment"
conda activate YOUR_CELLPOSE_ENV
python Segmentation/segment_tracking_projections.py "/path/to/experiment"
```

These generate maximum-Z intensity projections and Cellpose territory labels for each FOV/timepoint, with provenance JSON. Add `--model "/path/to/weights"` for custom projection weights, or `--cpu` if needed. Projection territories are only grouping guidance.

Create the review environment once (`conda env create -f CondaEnvironment/tracking-review.yaml`), then:

```bash
conda activate tracking-review
python Segmentation/experiment_cell_tracking.py "/path/to/experiment" --nt 10 --nz 14
python Segmentation/review_experiment_cell_ids.py "/path/to/experiment"
```

Replace 10 and 14 with the actual timepoint and Z counts. The proposal script writes `experiment_cell_ids.draft.json`; the reviewer uses a separate manual draft. A working Qt6 desktop/WSLg session is required for napari.

## 2. Stage 1 — Reconstruct cells within each timepoint
Select the FOV and a local label in the **Local Cellpose labels** layer. Start a new 3D cell, then add labels across Z using **Add selected label** (F), or group unassigned labels from a selected projection territory. Space/E advance/back one Z plane. Use **Use selected 3D cell** to edit an existing object; finish it before starting another. Orange outlines are unassigned, green belong to the active object, blue to other objects, and white marks selection.

Inspect every Z plane; multiple fragments may belong to one biological cell. Merged cells cannot be split here. Accept reconstruction for each T; confirm any intentionally omitted local regions. Progress squares turn from orange to blue. Repeat for all FOVs and save the draft.

## 3. Stage 2 — Link cells across time
Switch stages. Select a reconstructed cell and start a new experiment cell ID or use a proposed track ID. Move through time (Space/E); select the corresponding reconstructed object and add it to the active track (F). Review proposals rather than assuming them correct. Finish each track and repeat. Use **Accept tracking (current FOV/ROI)** after reviewing the entire FOV; confirm any reconstructed cells intentionally left untracked. Accepted FOV progress turns purple. Use Undo last edit and Save draft as needed; record reasons for excluded frames.

## 4. Finalize and retain identities
After both stages are accepted, choose **Finalize all FOVs** and enter the reviewer name. Preserve `experiment_cell_ids.json`: it maps local labels to reconstruction IDs and persistent experiment IDs, with null assignments for omissions. Original pixel data and masks are unchanged. Repeat Guide08 to publish these identities with the image metadata. Persistent identities enable multidimensional aggregation, but do not themselves calculate 3D/4D FPRM measurements (Guide10).
