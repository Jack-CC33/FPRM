# Batch cell segmentation with Cellpose
*FPRM workflow | Step 2: From single-channel fluorescence planes to cell labels and ROIs*

## 1. Prepare the inputs and environment
Complete Guide01. The experiment directory should contain `I_<basename>.tif` images and their corresponding P/S images, preferably with `metadata.json`. Install Cellpose-SAM and the repository's cell segmentation dependencies in a dedicated Cellpose environment. Use a desktop session with Tk file dialogs; GPU acceleration is optional. Use a validated custom model (Guide03) or confirm that the default CPSAM model works on representative fields.

## 2. Run batch segmentation
From the FPRM repository root, activate your Cellpose environment (replace the environment name below with your local name):

```bash
conda activate YOUR_CELLPOSE_ENV
python Segmentation/batch_segment_cells.py
```

Select the experiment directory. Choose the default CPSAM model or browse to custom model weights, then choose whether to use a GPU. The script processes each `I_*.tif` independently as a 2D image. For a single image, use `python Segmentation/segment_cells.py` instead.

## 3. Inspect the outputs
For each input basename `b`, the following files are written in the experiment directory:

| File | Contents |
|---|---|
| `FPRM_Step2_CellLabels_b.tif` | Integer instance labels; 0 = background |
| `FPRM_Step2_CellSegmentationOutlines_b_rois.zip` | ImageJ cell outlines for Step 4 |
| `FPRM_Step2_Metadata_b.json` | Model, segmentation settings and input provenance |

Open representative I images and matching ROI archives in Fiji or overlay integer labels in napari. Check cell boundaries, touching cells, missed or fragmented objects, and dim/out-of-focus planes. Labels are local to each plane, not persistent biological identities. Do not edit the label TIFF and ROI archive independently.

## 4. Release the segmentation for analysis
Check the terminal for skipped or failed files and confirm that every intended input has all three outputs. Existing outputs are protected from accidental overwrite; archive a previous set or use a separate processing directory before changing the model. Correct systematic segmentation errors through model refinement before continuing. Later 3D review can group fragments but cannot split merged cells.

**Next:** Guide06 to identify mitochondrial and cytoplasmic compartments.

*Scripts: `Segmentation/batch_segment_cells.py`; `Segmentation/segment_cells.py`.*
