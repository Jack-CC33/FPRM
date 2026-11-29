# Unattended / headless Step 4 (development option)

The original interactive and validated batch macros remain unchanged. Add the two files in `Analysis/` to the existing FPRM repository.

## Run

With a complete experiment folder containing `metadata.json` and the standard Step 1–3 files, run in any Python environment (the launcher uses only the standard library):

```bash
python Analysis/run_headless_analysis.py "/path/to/experiment" --fiji "/path/to/Fiji.app/fiji"
```

Older Linux installations may use `ImageJ-linux64` instead of `fiji`. Windows example, using the installation's actual executable:

```powershell
python Analysis/run_headless_analysis.py "D:\FPRM\Experiment01" --fiji "C:\Fiji.app\ImageJ-win64.exe"
```

If no experiment metadata is available, supply both numerical standards explicitly (example values, not universal standards):

```bash
python Analysis/run_headless_analysis.py /path/to/experiment --fiji /path/to/Fiji.app/fiji --spvit 0.455 --spfree 0.909
```

The Python launcher extracts each Cellpose ROI ZIP into a temporary folder, in its original ZIP entry order, without modifying the ZIP. It passes the data folder and the temporary ROI root to `FPRM_HeadlessBatchSingleCellCalculations.ijm` and checks a completion marker. The macro has no file dialogs, uses hidden batch-mode images, and writes the existing 23-column results and four Step 4 maps with the normal incremented run suffix. Files with missing prerequisites are skipped; other errors abort, preserving any files already written. A failed run can therefore leave partial outputs. The next run reserves a new suffix rather than overwriting them. A fresh Fiji instance and no concurrent analysis writers are assumed.

## Why this differs from the desktop macro

True Java headless mode does not support the legacy ROI Manager. This version opens individual ROI files onto the selected hidden image, uses `selectImage`, calls `getValue("IntDen limit")` / `getValue("Area limit")` / `getValue("X limit")` / `getValue("Y limit")` rather than opening a Results window, and adds the 2-D compartment maps directly rather than concatenating windows and performing sum projections. Pixel calibration remains sourced from P; masks receive it in memory. Dimensions are checked for each input plane; I and S are checked against P. The same independent nonzero intensity support, thresholds, color scaling, CMRatio and exclusion rules from the supplied working macro are retained. The Cell ID image is drawn directly, with explicitly zero-based ROI labels matching `Cell_Index`; visual labels may differ from the original ROI Manager flatten output. The analysis JSON identifies this macro and the ROI index convention.

The launcher's `--headless -batch` flags are intended for Fiji, not for an arbitrary unpatched ImageJ 1.x JAR. See [Fiji headless documentation](https://imagej.net/learn/headless) and [ImageJ ROI Manager headless limitation](https://github.com/imagej/imagej-legacy/issues/153). Fiji versions differ; if a legacy operation fails in true headless mode, Linux users can install/use Xvfb and invoke:

```bash
python Analysis/run_headless_analysis.py /path/to/experiment --fiji /path/to/Fiji.app/fiji --virtual-display
```

This alternative launches Fiji under a virtual graphical display and omits `--headless`. It is unattended but not true Java headless mode. The original validated desktop batch macro remains the fallback.

## Validation before collaborator use

- Copy one complete field of view to a test directory and run with the same calibration used in the successful original batch run.
- Compare the 23-column table, ROI exclusions, raw S/P and relative free NADH maps, and colormapped image to the original run. Check numerical tolerances and spatial calibration, not exact equality of the diagnostic Cell ID RGB rendering.
- Compare the actual exclusion lists and cell indices. Check both a frame with no valid cells and one with missing masks.
- Test multiple frames, file paths containing spaces, and reanalysis suffixes.

The Python launcher compiles, and extraction of the supplied eight-entry ZIP was verified byte-for-byte in archive order. The IJM was statically reviewed against the supplied working macro and current built-in macro documentation. Fiji is not installed in the development sandbox, so neither real headless execution nor the virtual-display fallback has been runtime-validated. Do not treat the headless implementation as a replacement for the collaborator-validated batch macro until the above checks pass.
