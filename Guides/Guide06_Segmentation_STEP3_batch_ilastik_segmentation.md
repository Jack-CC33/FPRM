# Batch mitochondrial and cytoplasmic segmentation
*FPRM workflow | Step 3: From a validated ilastik classifier and cell labels to compartment masks*

## 1. Configure the classifier and environment
Complete Guide05 and obtain a validated two-class ilastik Pixel Classification project (`.ilp`; see Guide04). Class 1 must represent mitochondria and class 2 nonmitochondrial pixels. Install ilastik separately and save its local executable/launcher path as a single line in `Segmentation/ilastik_path.txt`. Use a launcher accessible from the operating system running Python. Save and close the trained project before inference.

From the repository root, create the general image-processing environment if needed:

```bash
conda env create -f CondaEnvironment/mito-segmentation.yaml
conda activate mito-segmentation
```

## 2. Run batch segmentation
```bash
python Segmentation/batch_segment_mitochondria.py
```

Select the experiment directory and the trained `.ilp` project. The script applies the classifier to each I image with complete Step 2 outputs, then constrains the prediction to segmented cells and generates the compartment masks. Tk dialogs require a graphical desktop (e.g., WSLg for WSL2).

## 3. Understand the intermediate files
All output filenames begin `FPRM_Step3_` and include the input basename.

| Output | Contents |
|---|---|
| `MitoPrediction_*.tif` | Unrestricted mitochondrial classifier prediction |
| `CellMask_*.tif` | Union of Cellpose cell regions |
| `MitoMask_*.tif` | Mitochondrial prediction inside cells |
| `CytoMask_*.tif` | Cell regions excluding mitochondria |
| `SegmentationReview_*.tif` | I image and compartment overlay for QC |
| `MitoPredictionMetadata_*.json`, `Metadata_*.json` | Classifier and mask-generation provenance |

The final three compartment masks are binary (0/255). Mito and Cyto are disjoint and together cover the CellMask. Here, Cyto denotes the nonmitochondrial cell compartment, not a separately trained cytoplasm classifier.

## 4. Review the segmentation
Inspect the review TIFFs: compare the grayscale I image with the cell outlines and mitochondrial overlay. Look for missed dim mitochondria, nuclear/background false positives, and poor cell boundaries. Check that compartment masks match the I image dimensions. Review the terminal for missing prerequisites or failed predictions. Retain the unrestricted prediction for diagnosing classifier errors independently of Cellpose.

**Next:** Guide07 for quantitative single-cell analysis.

*Scripts: `batch_segment_mitochondria.py`; `segment_mitochondria.py`; `generate_compartment_masks.py` (all in `Segmentation/`).*
