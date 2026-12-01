# Batch single-cell FPRM calculations
*FPRM workflow | Step 4: From polarized fluorescence and compartment masks to per-plane measurements*

## 1. Prepare the experiment
Complete Guides01, 05 and 06. Each plane needs matching P, S and I images, the Step 2 ROI ZIP, and Step 3 cell, mitochondrial and cytoplasmic masks. Verify the calibration standards in `metadata.json`. P supplies spatial calibration; the analysis applies it to the masks in memory. Use a current Fiji installation and the repository's current macros.

## 2. Run the analysis
For unattended processing, activate the image-processing environment from the repository root and provide the actual Fiji executable path:

```bash
conda activate mito-segmentation
python Analysis/run_headless_analysis.py \
    "/path/to/experiment" --fiji "/path/to/Fiji.app/fiji"
```

Use `ImageJ-linux64` if that is the name of your Linux executable. With no `metadata.json`, supply both `--spvit` and `--spfree` using your measured standards. On Linux, `--virtual-display` (requires Xvfb) is an alternative when true headless mode fails. For desktop batch processing, run `Analysis/FPRM_BatchSingleCellCalculations.ijm` in Fiji and follow its prompts. For one plane, use `Analysis/FPRM_SingleCellCalculations_AutomatedSegmentation.ijm`.

## 3. Interpret the results
For each cell and compartment, S/P is the ratio of summed S to summed P intensities. The default support sums nonzero P and S independently. Relative free NADH = (S/P − SPvit)/(SPfree − SPvit); values are not clipped for quantitative analysis. The cytoplasmic-to-mitochondrial ratio compares their relative free NADH values. Invalid measurements are excluded; review exclusion reasons and valid-P areas.

Each plane produces `FPRM_Step4_` files:

| Output | Contents |
|---|---|
| `Single_Cell_Results_*.txt` | 23-column tab-separated quantitative table |
| `SP_*.tiff`, `FreeNADH_*.tif` | Float32 maps of compartment measurements |
| `FreeNADH_Colormapped_*.tif` | 8-bit display-scaled map (0–255) |
| `CellID_*.tif` | Cell/ROI identification image |
| `AnalysisMetadata_*.json` | Calibration, settings and exclusions |

## 4. Verify and retain the run
Check completion logs and compare selected TIFF pixel values with mitochondrial and cytoplasmic table values using Fiji. Raw maps retain negative values; display maps clip to color limits recorded in metadata. Use tables for quantitative comparisons, not display colors. The default measurement support and minimum valid-P area are recorded in the analysis metadata. Repeat runs use incremented suffixes; keep matching tables, maps and JSON from the same run.

**Next:** Guide08 to publish metadata, or Guide09 first if persistent 3D/4D cell identities are needed.
