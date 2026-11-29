# Step 4 quantitative TIFF map correction

Replace the two macros in `Analysis/`. Keep the working single-image macro and `run_headless_analysis.py` unchanged. The patch is based on the previously uploaded batch macro and the previously distributed headless macro; preserve any later local edits you made independently.

The earlier headless version passed literal names such as `value=SP_cyto` inside ImageJ command-option strings. The supplied faulty outputs contain 1.25 for every nonzero floating-point pixel and 1 for every nonzero colormapped pixel, consistent with default rather than computed multiplication operands. Both updated macros avoid this by assigning numeric values via `setPixel`, at coordinates within the current ROI and the compartment mask. Negative free-NADH values are retained in the raw float map; the existing ColorMap function still clamps display values to 0–255. The original sum-of-contributions behavior is preserved if ROI polygons overlap. Compartment masks must be mutually exclusive and subsets of the cell mask, as guaranteed by Step 3. Output maps inherit P's spatial calibration. The metadata field `map_writer` identifies the corrected implementation.

## Validate before processing an entire dataset

1. Open and run `Tests/test_quantitative_map_writing.ijm` in Fiji in a fresh session. This uses the exact production map-writing function and checks both float values (including negative values), 8-bit values, background and TIFF save/reopen. Expected log marker: `FPRM_MAP_TEST_PASSED`. The test leaves its tiny TIFF files in a uniquely named temporary folder.
2. Run either corrected batch macro on a small test directory with complete Step 4 inputs. The normal version uses the existing dialogs; the headless version uses the existing Python launcher.
3. Compare raw TIFF pixel values with the Mito_SP/Cyto_SP, Mito_RelativeFreeNADH/Cyto_RelativeFreeNADH and Mito_ColorValue/Cyto_ColorValue columns of Single_Cell_Results from the same run. Float values should agree within the table's three-decimal rounding; integer values should match exactly for nonoverlapping ROIs. Background remains zero. No original result files are overwritten because run suffixing is unchanged.
4. Repeat metadata distribution if corrected Step 4 images need metadata-bearing copies. The private A–S analysis reads original P/S and masks, rather than these visualization maps, so this map defect does not by itself invalidate those calculations.

The supplied TIFFs were inspected in Python. The updated macros and test macro have not been executed in Fiji here. The supplied example metadata sidecars refer to different Z planes than the supplied TIFFs, so the comparisons use the matching per-plane results tables rather than those sidecars.
