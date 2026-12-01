# Training a Cellpose cell segmentation model
*FPRM workflow | From annotated fluorescence images to validated Cellpose-SAM weights*

## 1. Prepare image–mask pairs
Use representative single-channel I (P + S) images and matching integer instance masks: 0 = background, 1, 2, … = distinct cells. Unlike a binary foreground mask, each touching cell must have a separate label. Match image dimensions and use filenames such as `I_example.tif` and `I_example_masks.tif`. Reserve independent fields of view for validation; avoid placing adjacent Z planes or timepoints from the same FOV in both sets.

## 2. Train using Cellpose
Activate your dedicated Cellpose environment with a working Cellpose-SAM installation. For existing TIFF annotations, arrange training and validation pairs in separate directories. The following command uses the official Cellpose-SAM fine-tuning starting parameters (replace paths with absolute paths):

```bash
python -m cellpose --train --dir "/path/to/train" --test_dir "/path/to/test" --learning_rate 0.00001 --weight_decay 0.1 --n_epochs 100 --train_batch_size 1 --model_name_out FPRM_cells_v1
```

Add `--use_gpu` if GPU support is configured. The default mask suffix is `_masks`; use `--mask_filter` for other annotation suffixes. Cellpose normally requires at least five masks per training image; adjust `--min_train_masks` deliberately if your fields contain fewer cells. The trained weights are saved under the training directory's `models/` folder.

Alternatively, launch `python -m cellpose` for GUI-based training (GUI dependencies required). Load images and their instance masks (Ctrl+M), correct outlines as needed and save each annotation (Ctrl+S). Use Models > Train new model (Ctrl+T), starting from the built-in CPSAM model. Keep all intended training examples together when retraining from the base model.

## 3. Validate and retain the model
Use the trained weights to segment held-out I images. Compare with manual labels and inspect missed cells, merged neighbors, fragmented cells, dim boundaries and edge objects. Assess instance-level segmentation quality, not just foreground overlap. Refine the dataset as necessary, reserving fresh independent fields for final validation.

Save versioned model weights and record Cellpose version, training images, parameters and validation results. Select these weights in Guide05. For Z-projection segmentation (Guide09), validate the model separately on projections or train projection-specific weights if necessary.

**References:** [Cellpose training documentation](https://cellpose.readthedocs.io/en/latest/train.html) · [GUI documentation](https://cellpose.readthedocs.io/en/latest/gui.html) · [Video tutorial](https://youtu.be/5qANHWoubZU?si=8x1uJz4vtcse_NiE). Match the documentation to your installed Cellpose version.
