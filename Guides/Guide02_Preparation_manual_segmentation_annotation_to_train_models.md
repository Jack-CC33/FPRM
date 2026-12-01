# Manual segmentation annotation for model training

*FPRM workflow | From raw TIFF images to shareable binary masks with `roi_annotator.py`*

## 1. Set up and launch

Install once with `conda env create -f environment.yml`, then `conda activate roi-annotator`. Keep `roi_annotator.py`, `roi_art.py` and the `icons` folder together, and start the tool with `python roi_annotator.py` (`--theme classic` gives a dark look). A PNG named `icons/my_icon_<your_name>.png` becomes your personal picture in the window.

## 2. Choose the images and identify yourself

Annotate one image folder per run, keeping training and validation fields in separate folders. Select the folder, then type your name as first initial, underscore, last name (`d_jones`). Choose **Pick files…** for a file browser, or **Use a naming rule…** (default `*.tif`; `I_*.tif` selects names starting with `I_`; `*` is any characters, `?` any single character). Images must be single-channel 2D planes; z-stacks and multichannel files are skipped.

## 3. Trace the structures

In **Draw outline** mode (`D`), hold the left mouse button and trace around each mitochondrion; overlapping outlines merge and holes are filled. Where two mitochondria touch, first choose **Draw boundary** (`B`) and drag along the contact line from edge to edge. It is saved as a 1-pixel gap of 0s that no 8-connected path can cross; outlines drawn later stop at the gap, and existing outlines are cut by it. Zoom with the scroll wheel, move with **Pan / zoom** (`Z`), and use the contrast sliders (top left; display only) for dim mitochondria. Fix mistakes with **Remove 1 outline** (`R`), **Remove 1 boundary** (`X`) and **Undo last remove** (`U`).

![Traced outlines and boundary on a synthetic image, the saved binary mask, and a pixel-level zoom of the gap. Outlines are magenta, the boundary is cyan; the mask is 1 inside structures and 0 elsewhere, including the gap.](Guide02_annotation_schematic.png)

*Illustration using synthetic data. Two touching mitochondria are separated by one boundary and traced as two outlines. In the zoom, cyan squares mark the gap; an extra corner pixel at the diagonal step keeps it 4-connected.*

## 4. Save with Wow!

Press **Wow!** (`W`) to write the mask and open the next image. There is no skip: an image without mitochondria gets an all-zero mask, a valid negative example. Closing the window early discards the image on screen; reopening the same images under your name reloads your work for editing. At the end you may add a session comment.

## 5. Collect and share the masks

Results are stored inside the image folder:

```text
<image folder>/ground_truth/d_jones/
    I_example_mask.tif     8-bit mask: 1 = mitochondria, 0 = other pixels
    I_example_rois.json    outlines and boundaries, for later editing
    session_info.txt       annotator, date, images, comment
```

Each mask has its image's dimensions and pixel size and the pair name used by the next step (`I_example.tif` with `I_example_mask.tif`). Copy the `_mask.tif` files next to their images in the training or validation directory, and keep the `.json` files with the originals. Share the whole `ground_truth/<name>/` folder with collaborators. Several people can annotate the same images in separate folders: train on one reviewed set per image and use the others to compare annotators (e.g., Dice). Masks look black in most viewers; use a 0–1 display range (Fiji: Image > Adjust > Brightness/Contrast).

---

Reference: `README.md` in the tool folder | Tool: `roi_annotator.py` | Next: `Guide03_Preparation_convert_manual_masks_for_ilastik_model_training.md`
