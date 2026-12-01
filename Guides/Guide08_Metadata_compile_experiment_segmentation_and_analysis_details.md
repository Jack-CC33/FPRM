# Compiling and distributing FPRM metadata
*FPRM workflow | From stage-specific records to portable TIFFs and comprehensive metadata*

## 1. Prepare the records
Complete the desired analysis steps. Keep the original experiment directory intact, including `metadata.json`, Step 2 and Step 3 JSON sidecars, and Step 4 analysis metadata with their corresponding TIFF maps. For multidimensional datasets, complete Guide09 first if persistent identities should be included. The accepted manifest is `experiment_cell_ids.json`, not a draft.

## 2. Publish metadata-bearing copies
From the repository root, run:

```bash
conda activate mito-segmentation
python Segmentation/metadata_distribution_and_cleanup.py \
    "/path/to/experiment"
```

The script automatically includes the accepted manifest when present. To publish an explicitly untracked dataset (including a multidimensional experiment awaiting review), add `--without-tracking`. To use an accepted manifest at another location, supply `--manifest "/path/to/experiment_cell_ids.json"`.

## 3. Understand the publication
A new `MetadataEmbedded` directory (or incremented `MetadataEmbedded_2`, etc.) contains metadata-bearing copies of eligible Step 2–4 TIFFs. Each carries JSON in private TIFF tag 65000. Step 4 copies additionally carry their own analysis-run information. Comprehensive `FPRM_CompleteMetadata_*.json` sidecars compile experiment settings, segmentation provenance, analysis settings and, if accepted, cell identity mappings. The accepted manifest is also copied when used.

The original TIFFs and metadata remain unchanged. Despite the script name, publication is not a deletion or archival operation. Raw P/S/I images, ROI archives and quantitative tables should still be retained separately with the experiment directory.

## 4. Verify and share
Check the terminal for successful publication and inspect representative complete JSON files. Ensure calibration, model provenance, analysis suffix and identity mappings are appropriate. The publisher checks decoded image pixels and supported TIFF tags when copying. To inspect embedded metadata in Python:

```python
import json, tifffile
with tifffile.TiffFile("/path/to/published_image.tif") as tif:
    record = json.loads(tif.pages[0].tags[65000].value)
```

Some image viewers ignore private tags or discard them when resaving; share JSON sidecars alongside TIFFs. Publish again after changing the analysis or accepting new tracking information; use the newest appropriate publication rather than relying on older root-level sidecars.

*Script: `Segmentation/metadata_distribution_and_cleanup.py`.*
