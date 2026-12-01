# Training an ilastik mitochondrial classifier

*FPRM workflow | From manually annotated TIFF masks to a validated `.ilp` project*

## 1. Prepare representative image–mask pairs

Train a separate classifier for each sample type and imaging condition where needed. Collect representative single-channel 2D fluorescence images with manually annotated binary masks of identical dimensions (1 = mitochondria; 0 = other pixels). Use the names `I_example.tif` and `I_example_mask.tif`. Keep several independent fields of view aside for validation; do not split adjacent time points or Z-planes of the same field between training and validation.

## 2. Generate sparse training labels

Set `FOLDER` to the training directory in `convert_labels_boundary.py`, leave `SPARSE = True`, and run the script in the configured Python environment. The `ilastik_labels` subfolder will contain `Labels_example.tif` files (0 = unlabeled, 1 = mitochondria, 2 = nonmitochondria). Import these, not the original binary masks.

The default samples 2% of eligible pixels per class (maximum 10,000). Mitochondrial labels are random; negative labels favor bright pixels and pixels near the mitochondrial interface, excluding the closest pixel where possible. Both biases are adjustable in the script.

![Binary ground truth and sparse training labels. Mitochondrial labels are uniform; nonmitochondrial labels favor the interface. Distance bands (px): up to 10, 10–30, and beyond 30, with target counts 10:3:1. Intensity bias is also applied.](Guide02_sampling_schematic.png)

*Illustration using synthetic data. Negative intensity bands (brightest 10%, middle 40%, dimmest 50%) target 10:3:1 label counts; intensity quotas take priority when bands are undersupplied.*

## 3. Create and train the ilastik project

Open ilastik and create a **Pixel Classification** project (`.ilp`). Under **Input Data**, add the original training images individually as Raw Data; verify the 2D axes. In **Feature Selection**, start with Gaussian intensity, Laplacian of Gaussian and Difference of Gaussians across several scales (e.g., 0.7–5 px; adjust to resolution).

Under **Training**, name the two classes in order: **1 Mitochondria; 2 Nonmitochondria**. Right-click Labels and choose **Import Labels**. Match each sparse label TIFF to its raw image, retaining the 1→1 and 2→2 mapping. Enable **Live Update**; inspect the Segmentation overlay and correct missed mitochondria or bright false positives with additional labels. Save the project after training.

## 4. Validate and release the model

Close the saved project. Run `segment_mitochondria.py` on independent validation images, selecting the `.ilp` and raw TIFF when prompted (configure the local `ilastik_path.txt` first). Compare each `MitoMask_*.tif` (0/1) with its untouched manual mask using an overlay and, where useful, foreground IoU = intersection / union. Apply the same Cellpose constraint to predictions if part of the intended workflow.

Inspect dim mitochondria, nuclei, out-of-focus fluorescence and cell boundaries. If corrections are needed, refine training and repeat on fresh held-out fields for final validation. Accept based on user-reviewed segmentation quality, not a fixed IoU target. Save a versioned, sample-specific `.ilp` and record the validation results.

---

Reference: [ilastik Pixel Classification documentation](https://www.ilastik.org/documentation/pixelclassification/pixelclassification) | Scripts: `convert_labels_boundary.py`; `segment_mitochondria.py`
