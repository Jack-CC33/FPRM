# Preparing CZI images for FPRM analysis
*FPRM workflow | From microscope acquisitions to calibrated single-channel TIFFs (Step 1)*

## 1. Prepare the acquisition files
Install Fiji with Bio-Formats. Collect the original CZI files for one experiment in which the polarization channel mapping and calibration standards are shared. Keep the original acquisitions unchanged. Create a new, empty processing directory; all subsequent steps will use this directory.

## 2. Extract the fluorescence channels
Open `Preparation/ImagePreparation.ijm` in Fiji (Plugins > Macros > Run). Select the first CZI, add further CZI files when prompted, and select the processing directory. Inspect the preview using the channel slider and identify P (parallel) and S (perpendicular). Channel numbers in the dialog start at 1. Assign descriptive, unique names to any additional channels, such as `TX` for transmitted light. `I` is reserved for the summed fluorescence image.

Enter the experimentally determined S/P calibration standards `SPvit` and `SPfree`, and a sample/condition note. Do not assume the displayed defaults apply to your experiment. Select **Use 32-bit sum** when P + S could exceed the native integer range; this avoids saturation in the summed image.

## 3. Understand the output files
Each XY plane is saved separately with a common basename. For example:

| File | Contents |
|---|---|
| `P_sample_t0_z0.tif` | Parallel fluorescence |
| `S_sample_t0_z0.tif` | Perpendicular fluorescence |
| `I_sample_t0_z0.tif` | P + S, used for segmentation |
| `TX_sample_t0_z0.tif` | Optional additional channel |
| `metadata.json` | Standards, channel names, sample note, sum mode and source files |

The zero-based `_tN`, `_zN` and `_roiN` suffixes are included only when their corresponding dimension has multiple entries. Multiple Bio-Formats series receive distinct ROI suffixes. Preserve these names and keep matching files together.

## 4. Verify preparation
Open several matching P/S/I planes in Fiji. Check channel identity, dimensions, pixel calibration (Image > Properties), and that I equals P + S without clipping. Confirm that the expected fields, Z planes and timepoints were exported and that `metadata.json` contains the correct standards. Do not proceed with mismatched or saturated data.

**Next:** Guide05 for cell segmentation if a validated model is available; Guides02–04 if model preparation is needed.

*Script: `Preparation/ImagePreparation.ijm`.*
