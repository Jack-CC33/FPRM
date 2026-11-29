// Step 4: run after Python compartment generation. Independent channel support retained.
////////   User options    ////////////////////////////////
// for log file
date = getTime();
user = getInfo("user.name");

// options
// Limit between lower (vitrified) & upper (fast rotation) bounds.  Applied to Relative Free NADH values.
pixel_lim_opt = 1;											// 0 to map grayscale 0-255 between SPvit & SPfree, 1 to map to defined limits, specified below
User_pixel_lims = newArray(0.0, 0.6);						// If pixel_lim_option set to 1, uses this relative free NADH range for grayscale image colormap


function ColorMap(RelativeFreeNADH_Measured, option, LimLow, LimHigh){
	// If option for cmap limits is 0 (option==0), use [0.0, 1.0] as 0-255 gray value range
	// If option==1, use user-defined limits as 0-255 gray value range
	px_low = 0;
	px_high = 255;
	
	// Set display range
	Low = 0.0;
	High = 1.0;
	if(option) {
		Low = LimLow;
		High = LimHigh;
	}
	
	// Scale Relative Free NADH between limits
	fraction = RelativeFreeNADH_Measured;
	scaled_fraction = (fraction-Low)/(High-Low);
	
	// Confine measurement to bounds for colormapped image
	if(scaled_fraction < 0) {
		scaled_fraction = 0;
	}
	if(scaled_fraction > 1) {
		scaled_fraction = 1;
	}
	
	// Convert scaled Relative Free NADH value to 0-255 range
	PxVal = px_low + (px_high-px_low)*scaled_fraction;
	
	return round(PxVal)
}





////////   MAIN    ////////////////////////////////
// All ratio denominators are checked explicitly; no Misc dialog needed.
run("Conversions...", " ");					// If 8/16/32-bit images are converted, no scaling of values.  For handling Masks.

// No GUI dialogs. The Python launcher supplies directory, extracted ROI root,
// and optionally explicit SPvit/SPfree. Paths are separated by tabs.
args = split(getArgument(), "\t");
if (args.length != 2 && args.length != 4) {
    exit("Use run_headless_analysis.py to supply the experiment directory and ROI files.");
}
batchDir = args[0] + File.separator;
roiRoot = args[1] + File.separator;
metadataPath = batchDir + "metadata.json";
if (!File.isDirectory(batchDir) || !File.isDirectory(roiRoot)) {
    exit("Invalid experiment or ROI directory.");
}
if (args.length == 4) {
    SPvit = parseFloat(args[2]);
    SPfree = parseFloat(args[3]);
    calibrationSource = "Command line";
} else {
    if (!File.exists(metadataPath)) {
        exit("metadata.json missing; supply both standards to launcher.");
    }
    metadataText = File.openAsString(metadataPath);
    SPvit = readJSONNumber(metadataText, "SPvit");
    SPfree = readJSONNumber(metadataText, "SPfree");
    calibrationSource = metadataPath;
}
if (isNaN(SPvit) || isNaN(SPfree) || SPvit<=0 || SPfree<=SPvit || SPfree>1e30) {
    exit("Invalid standards");
}
if (nImages>0) {
    exit("Close existing images before analysis.");
}
setBatchMode(true);
files = getFileList(batchDir);
Array.sort(files);
processed = 0;
skipped = 0;
for (batchIndex=0; batchIndex<files.length; batchIndex++) {
    name = files[batchIndex];
    if (!startsWith(name,"I_") || !endsWith(name,".tif")) {
        continue;
    }
    b = substring(name,2,lengthOf(name)-4);
    required = newArray("P_"+b+".tif", "S_"+b+".tif", "FPRM_Step2_CellSegmentationOutlines_"+b+"_rois.zip", "FPRM_Step3_CellMask_"+b+".tif", "FPRM_Step3_CytoMask_"+b+".tif", "FPRM_Step3_MitoMask_"+b+".tif");
    missing = "";
    for (k=0; k<required.length; k++) {
        if (!File.exists(batchDir+required[k])) {
            missing = missing + " " + required[k];
        }
    }
    if (missing!="") {
        print("Skipping " + name + ": missing" + missing);
        skipped++;
        continue;
    }
    path = batchDir + name;
    date = getTime();

dir = File.getParent(path);                            // pull out the folder name


I_fname = File.getName(path);                          // file name
dotposition = lastIndexOf(I_fname,".");
basename = substring(I_fname, 2, dotposition);         // base name of image to be analyzed (prefix removed)

// Needed file names
P_fname = dir + File.separator + "P_" + basename + ".tif";
S_fname = dir + File.separator + "S_" + basename + ".tif";

cellrois_fname = dir + File.separator + "FPRM_Step2_CellSegmentationOutlines_" + basename + "_rois.zip";

cellmask_fname = dir + File.separator + "FPRM_Step3_CellMask_" + basename + ".tif";
cytomask_fname = dir + File.separator + "FPRM_Step3_CytoMask_" + basename + ".tif";
mitomask_fname = dir + File.separator + "FPRM_Step3_MitoMask_" + basename + ".tif";

// Reserve a common run suffix across all outputs, incremented if previous run is detected.
runNumber=1;
do {
 suffix="";
 if (runNumber>1) {
     suffix="_"+runNumber;
 }
 // Save file names
 FPRM_CellID_img_fname = dir + File.separator + "FPRM_Step4_CellID_" + basename + suffix + ".tif";
 FPRM_SP_img_fname = dir + File.separator + "FPRM_Step4_SP_" + basename + suffix + ".tiff";
 FPRM_FreeNADH_img_fname = dir + File.separator + "FPRM_Step4_FreeNADH_" + basename + suffix + ".tif";
 FPRM_FreeNADH_Colormapped_img_fname = dir + File.separator + "FPRM_Step4_FreeNADH_Colormapped_" + basename + suffix + ".tif";
 FPRM_Results_fname = dir + File.separator + "FPRM_Step4_AnalysisMetadata_" + basename + suffix + ".json";
 FPRM_Condensed_Results_fname = dir + File.separator + "FPRM_Step4_Single_Cell_Results_" + basename + suffix + ".txt";

 collision = (File.exists(FPRM_CellID_img_fname) || File.exists(FPRM_SP_img_fname) || File.exists(FPRM_FreeNADH_img_fname) || File.exists(FPRM_FreeNADH_Colormapped_img_fname) || File.exists(FPRM_Results_fname) || File.exists(FPRM_Condensed_Results_fname));
 runNumber++;
} while (collision);

excluded = "";
///////////////////////////////////////////////////////////////////////////
// Open needed files & Create Masked Images
open(P_fname); // 32-bit
run("Select None");
rename("P");
getPixelSize(spatialUnit, pixelWidth, pixelHeight);
getDimensions(refWidth, refHeight, refChannels, refSlices, refFrames);
checkPlane("P", refWidth, refHeight);
areaUnits = squaredAreaUnit(spatialUnit);

open(S_fname); // 32-bit
run("Select None");
rename("S");
checkPlane("S", refWidth, refHeight);
checkSpatialCalibration("S", spatialUnit, pixelWidth, pixelHeight);

getDimensions(nx, ny, ch, slices, nz);

// cell mask
open(cellmask_fname); // 8-bit
run("Select None");
run("Divide...", "value=255.00000 ");
rename("Cell Mask");
checkPlane("Cell Mask", refWidth, refHeight);
setVoxelSize(pixelWidth, pixelHeight, 1, spatialUnit);


// ZIP entry order is preserved by the launcher; Cell_Index remains zero based.
roiDir = roiRoot + basename + File.separator;
if (!File.isDirectory(roiDir)) {
    exit("Missing extracted ROI directory: " + basename);
}
roiFiles = getFileList(roiDir);
Array.sort(roiFiles);
n_roi = roiFiles.length;

run("Conversions...", "scale calibrate");
selectImage("P");
run("16-bit");
selectImage("S");
run("16-bit");
run("Conversions...", " ");

imageCalculator("Multiply create 16-bit", "P", "Cell Mask");
rename("P Cell Body");
imageCalculator("Multiply create 16-bit", "S", "Cell Mask");
rename("S Cell Body");


// cytoplasm mask
open(cytomask_fname); // 8-bit
run("Select None");
run("Divide...", "value=255.00000");
rename("Cyto Mask");
checkPlane("Cyto Mask", refWidth, refHeight);
setVoxelSize(pixelWidth, pixelHeight, 1, spatialUnit);

imageCalculator("Multiply create 16-bit", "P", "Cyto Mask");
rename("P Cyto");
imageCalculator("Multiply create 16-bit", "S", "Cyto Mask");
rename("S Cyto");

open(mitomask_fname); // 8-bit
run("Select None");
run("Divide...", "value=255.00000");
rename("Mito Mask");
checkPlane("Mito Mask", refWidth, refHeight);
setVoxelSize(pixelWidth, pixelHeight, 1, spatialUnit);

imageCalculator("Multiply create 16-bit ", "P", "Mito Mask");
rename("P Mito");
imageCalculator("Multiply create 16-bit", "S", "Mito Mask");
rename("S Mito");





///////////////////////////////////////////////////////////////////////////
open(path);
rename("I reference");
checkPlane("I reference", refWidth, refHeight);
checkSpatialCalibration("I reference", spatialUnit, pixelWidth, pixelHeight);
close();
print("Reference unit: [" + spatialUnit + "]");
checkSpatialCalibration("P", spatialUnit, pixelWidth, pixelHeight);
checkSpatialCalibration("S", spatialUnit, pixelWidth, pixelHeight);
checkSpatialCalibration("Cyto Mask", spatialUnit, pixelWidth, pixelHeight);
checkSpatialCalibration("Mito Mask", spatialUnit, pixelWidth, pixelHeight);
File.saveString("Cell_Index\tCell_Area\tCell_Centroid_X\tCell_Centroid_Y\tCell_Intensity\tCell_SP\tCell_RelativeFreeNADH\tCytoMito_RelativeFreeNADH_Ratio\tMito_Area\tMito_Intensity\tMito_SP\tMito_RelativeFreeNADH\tCyto_Area\tCyto_Intensity\tCyto_SP\tCyto_RelativeFreeNADH\tMito_AreaFraction\tCell_ValidP_Area\tMito_ValidP_Area\tCyto_ValidP_Area\tMito_ColorValue\tCyto_ColorValue\tArea_Units\n", FPRM_Condensed_Results_fname);
// Measure Full Cell average P, average S, P/S ratio, error of P/S, and P+S Integrated Intensity


newImage("SP_raw_values", "32-bit grayscale-mode", nx, ny, 1, 1, nz);
newImage("RelativeFreeNADH_raw_values", "32-bit grayscale-mode", nx, ny, 1, 1, nz);
newImage("RelativeFreeNADH_colormapped", "8-bit grayscale-mode", nx, ny, 1, 1, nz);

// iterating over multiple cells per FOV
for(roi = 0; roi < n_roi; roi++) {
	log_str = "ROI: " + d2s(roi,0);
	print(log_str);
	
	// FULL CELL MEASUREMENT
	selectImage("P Cell Body");
	setThreshold(1, 65535, "raw");
	loadSelection(roiDir + roiFiles[roi]);

	Pcell = getValue("IntDen limit");
	Parea = getValue("Area limit");
	
	Xcentroid = getValue("X limit");
	Ycentroid = getValue("Y limit");

	
	selectImage("S Cell Body");
	setThreshold(1, 65535, "raw");
	loadSelection(roiDir + roiFiles[roi]);

	Scell = getValue("IntDen limit");

	
	if (Parea<30 || Pcell<=0 || Scell<=0 || isNaN(Pcell) || isNaN(Scell)){
        excluded = addExclusion(excluded, roi, "invalid cell");
		continue;
	}
	
	ValidP_cell = Parea;
    selectImage("Cell Mask");
    loadSelection(roiDir + roiFiles[roi]);
    setThreshold(1,1,"raw");

    Area_cell = getValue("Area limit");
    resetThreshold();

	SP_cell = Scell / Pcell;
	RelativeFreeNADH_cell = (SP_cell - SPvit) / (SPfree - SPvit);
	Icell = Pcell + Scell;
	
	
	// CYTO MEASUREMENT
	selectImage("P Cyto");
	run("Conversions...", "scale");
	run("16-bit");
	setThreshold(1, 65535, "raw");
	loadSelection(roiDir + roiFiles[roi]);

	Pcyto = getValue("IntDen limit");
	Parea = getValue("Area limit");
	run("Conversions...", " ");

	
	selectImage("S Cyto");
	run("Conversions...", "scale");
	run("16-bit");
	setThreshold(1, 65535, "raw");
	loadSelection(roiDir + roiFiles[roi]);

	Scyto = getValue("IntDen limit");
	run("Conversions...", " ");

	
	if (Parea==0 || Pcyto<=0 || Scyto<=0 || isNaN(Pcyto) || isNaN(Scyto)){
        excluded = addExclusion(excluded, roi, "invalid cytoplasm");
		continue;
	}
	
	ValidP_cyto = Parea;
    selectImage("Cyto Mask");
    loadSelection(roiDir + roiFiles[roi]);
    setThreshold(1,1,"raw");

    Area_cyto = getValue("Area limit");
    resetThreshold();

	SP_cyto = Scyto / Pcyto;
	RelativeFreeNADH_cyto = (SP_cyto - SPvit) / (SPfree - SPvit);
	Icyto = Pcyto + Scyto;
	
	RelativeFreeNADH_cyto_color = ColorMap(RelativeFreeNADH_cyto, pixel_lim_opt, User_pixel_lims[0], User_pixel_lims[1]);
	
	// MITO MEASUREMENT
	selectImage("P Mito");
	run("Conversions...", "scale");
	run("16-bit");
	setThreshold(1, 65535, "raw");
	loadSelection(roiDir + roiFiles[roi]);

	Pmito = getValue("IntDen limit");
	Parea = getValue("Area limit");
	run("Conversions...", " ");

	
	selectImage("S Mito");
	run("Conversions...", "scale");
	run("16-bit");
	setThreshold(1, 65535, "raw");
	loadSelection(roiDir + roiFiles[roi]);

	Smito = getValue("IntDen limit");
	run("Conversions...", " ");

	
	if (Parea==0 || Pmito<=0 || Smito<=0 || isNaN(Pmito) || isNaN(Smito)){
		excluded = addExclusion(excluded, roi, "invalid mitochondria");
		continue;
	}
	
	ValidP_mito = Parea;
    selectImage("Mito Mask");
    loadSelection(roiDir + roiFiles[roi]);
    setThreshold(1,1,"raw");

    Area_mito = getValue("Area limit");
    resetThreshold();

	SP_mito = Smito / Pmito;
	RelativeFreeNADH_mito = (SP_mito - SPvit) / (SPfree - SPvit);
	Imito = Pmito + Smito;
	
	Pcell = Pcyto + Pmito;
	Scell = Scyto + Smito;
	
	RelativeFreeNADH_mito_color = ColorMap(RelativeFreeNADH_mito, pixel_lim_opt, User_pixel_lims[0], User_pixel_lims[1]);
	
    if (Area_cell<=0 || Area_mito<=0 || Area_cyto<=0 || RelativeFreeNADH_mito==0 || isNaN(RelativeFreeNADH_mito)) {
        excluded = addExclusion(excluded, roi, "undefined CMRatio");
        continue;
    }
	// ROI - SPcyto - Cytoplasm intensity
	
	
	
	// raw S/P value image
	selectImage("Cell Mask");
	run("Duplicate...", "title=MaskCopy ignore");
	setBackgroundColor(0,0,0);
	loadSelection(roiDir + roiFiles[roi]);
	run("Clear Outside");
	
	imageCalculator("Multiply create 32-bit", "Cyto Mask", "MaskCopy");  // this gives wrong size image from mask generation macro sometimes
	rename("CytoROI");
	run("Multiply...", "value=SP_cyto");
	imageCalculator("Add", "SP_raw_values", "CytoROI");
	selectImage("CytoROI");
	close();
	
	// raw RelativeFreeNADH value image
	imageCalculator("Multiply create 32-bit", "Cyto Mask", "MaskCopy");  // this gives wrong size image from mask generation macro sometimes
	rename("CytoROI");
	run("Multiply...", "value=RelativeFreeNADH_cyto");
	imageCalculator("Add", "RelativeFreeNADH_raw_values", "CytoROI");
	selectImage("CytoROI");
	close();
	
	// color-mapped RelativeFreeNADH image
	imageCalculator("Multiply create", "Cyto Mask", "MaskCopy");
	rename("CytoROI");
	run("Multiply...", "value=RelativeFreeNADH_cyto_color");
	run("8-bit");
	imageCalculator("Add", "RelativeFreeNADH_colormapped", "CytoROI");
	selectImage("CytoROI");
	close();
	
	log_str = "\tCyto: " + d2s(RelativeFreeNADH_cyto,2) + "         " + d2s(RelativeFreeNADH_cyto_color,0);
	print(log_str);

	
	// ROI - PSmito - Mitochondria intensity
	
	// raw S/P value image
	imageCalculator("Multiply create 32-bit", "Mito Mask", "MaskCopy");
	rename("MitoROI");
	run("Multiply...", "value=SP_mito");

	imageCalculator("Add", "SP_raw_values", "MitoROI");
	selectImage("MitoROI");
	close();
	
	// raw RelativeFreeNADH image
	imageCalculator("Multiply create 32-bit", "Mito Mask", "MaskCopy");  // this gives wrong size image from mask generation macro sometimes
	rename("MitoROI");
	run("Multiply...", "value=RelativeFreeNADH_mito");

	imageCalculator("Add", "RelativeFreeNADH_raw_values", "MitoROI");
	selectImage("MitoROI");
	close();
	
	// color-mapped RelativeFreeNADH image
	imageCalculator("Multiply create", "Mito Mask", "MaskCopy");
	rename("MitoROI");
	run("Multiply...", "value=RelativeFreeNADH_mito_color");
	run("8-bit");

	imageCalculator("Add", "RelativeFreeNADH_colormapped", "MitoROI");
	selectImage("MitoROI");
	close();
	
	selectImage("MaskCopy");
	close(); 
	
	log_str = "\tMito: " + d2s(RelativeFreeNADH_mito,2) + "         " + d2s(RelativeFreeNADH_mito_color,0);
	print(log_str);
	
	
	
	// Cyto/Mito RATIO MEASUREMENT
	CMRatio = RelativeFreeNADH_cyto / RelativeFreeNADH_mito;

	// ROI - Total Integrated Intensity - Cellbody avg S/P - Relative Free NADH (cell avg) - SPcyto/SPmito
	
	// Condensed Results String
	// Cell # -- Cell Area -- Cell centroid X -- Y -- Cell Int -- Cell S/P -- Cell relative free NADH -- CytoMitoRatio (RelativeFreeNADH_cyto/RelativeFreeNADH_mito) -- Mito Area -- Mito Int -- Mito S/P -- Mito relative free NADH -- Cyto Area -- Cyto Int -- Cyto S/P -- Cyto relative free NADH
	Condensed_str = d2s(roi,0) + "\t" + d2s(Area_cell,9) + "\t" + d2s(Xcentroid,3) + "\t" + d2s(Ycentroid,3) + "\t" + d2s(Icell,0) + "\t" + d2s(SP_cell,3) + "\t" + d2s(RelativeFreeNADH_cell,3) + "\t" + d2s(CMRatio,3) + "\t";
	Condensed_str = Condensed_str + d2s(Area_mito,9) + "\t" + d2s(Imito,0) + "\t" + d2s(SP_mito,3) + "\t" + d2s(RelativeFreeNADH_mito,3) + "\t";
	Condensed_str = Condensed_str + d2s(Area_cyto,9) + "\t" + d2s(Icyto,0) + "\t" + d2s(SP_cyto,3) + "\t" + d2s(RelativeFreeNADH_cyto,3);
	Condensed_str = Condensed_str + "\t" + d2s(Area_mito/Area_cell,6) + "\t" + ValidP_cell + "\t" + ValidP_mito + "\t" + ValidP_cyto + "\t" + RelativeFreeNADH_mito_color + "\t" + RelativeFreeNADH_cyto_color;
	Condensed_str = Condensed_str + "\t" + areaUnits;
	File.append(Condensed_str, FPRM_Condensed_Results_fname);
}


// Save results
open(path);
run("Select None");
run("16-bit");
rename("I");
run("RGB Color");
setForegroundColor(255,255,0);
setColor(255,255,0);
setFont("SansSerif", 12, "bold");
for (labelIndex=0; labelIndex<n_roi; labelIndex++) {
    loadSelection(roiDir + roiFiles[labelIndex]);
    getSelectionBounds(rx, ry, rw, rh);
    run("Draw");
    run("Select None");
    drawString("" + labelIndex, maxOf(0, rx+rw/2), maxOf(12, ry+rh/2));
}
rename("Cell ID");
saveAs("Tiff", FPRM_CellID_img_fname);

selectImage("SP_raw_values");
saveAs("Tiff", FPRM_SP_img_fname);

selectImage("RelativeFreeNADH_raw_values");
saveAs("Tiff", FPRM_FreeNADH_img_fname);

selectImage("RelativeFreeNADH_colormapped");
saveAs("Tiff", FPRM_FreeNADH_Colormapped_img_fname);


// Write structured analysis record only after all maps are saved.
low = 0; high = 1;
if (pixel_lim_opt) {
    low = User_pixel_lims[0]; high = User_pixel_lims[1];
}
j = "{\n" + "\"schema_version\":\"1.0\",\n";
j = j + "\"basename\":" + jsonString(basename) + ",\n";
j = j + "\"script\":\"FPRM_HeadlessBatchSingleCellCalculations.ijm\",\n";
j = j + "\"roi_index_order\":\"zero-based ZIP entry order\",\n";
j = j + "\"timestamp_ms\":" + d2s(date,0) + ",\n\"user\":" + jsonString(user) + ",\n";
j = j + "\"SPvit\":" + SPvit + ",\n\"SPfree\":" + SPfree + ",\n";
j = j + "\"calibration_source\":" + jsonString(calibrationSource) + ",\n";
j = j + "\"color_limits\":[" + low + "," + high + "],\n\"color_mode\":" + pixel_lim_opt + ",\n";
j = j + "\"measurement_support\":\"independent_nonzero\",\n\"minimum_P_area\":30,\n";
j = j + "\"area_units\":" + jsonString(areaUnits) + ",\n";
j = j + "\"excluded_cells\":[" + excluded + "],\n\"roi_count\":" + n_roi + ",\n";
j = j + "\"run_suffix\":" + jsonString(suffix) + ",\n\"imagej_version\":" + jsonString(getVersion()) + "\n}";
File.saveString(j, FPRM_Results_fname);

// Close all windows

close("*");

    processed++;
}
setBatchMode(false);
print("Batch complete: " + processed + " processed; " + skipped + " skipped.");
File.saveString("complete", roiRoot + "complete.txt");
print("FPRM_HEADLESS_COMPLETE");
// Read unique top-level numeric fields in the Step 1 generated JSON.
// Not a general JSON parser; the generated schema puts calibration before notes.
function readJSONNumber(json, key) {
    token = "\"" + key + "\"";
    start = indexOf(json, token);
    if (start < 0) {
        exit("Missing metadata field: " + key);
    }
    rest = substring(json, start + lengthOf(token));
    rest = trim(rest);
    if (!startsWith(rest, ":")) {
        exit("Invalid metadata field: " + key);
    }
    rest = trim(substring(rest, 1));
    end = 0;
    while (end < lengthOf(rest)) {
        ch = substring(rest, end, end + 1);
        if (indexOf("0123456789.eE+-", ch) < 0) {
            break;
        }
        end = end + 1;
    }
    numberText = substring(rest, 0, end);
    if (!matches(numberText, "-?(0|[1-9][0-9]*)([.][0-9]+)?([eE][+-]?[0-9]+)?")) {
        exit("Invalid numeric metadata field: " + key);
    }
    tail = trim(substring(rest, end));
    if (!startsWith(tail, ",") && !startsWith(tail, "}")) {
        exit("Invalid numeric metadata field: " + key);
    }
    value = parseFloat(numberText);
    if (isNaN(value)) {
        exit("Invalid numeric metadata field: " + key);
    }
    return value;
}

function addExclusion(existing, roi, reason) {
    if (lengthOf(existing)>0) {
        existing = existing + ",";
    }
    return existing + "{\"roi\":" + roi + ",\"reason\":" + jsonString(reason) + "}";
}
function jsonString(value) {
    value = replace(value, "\\", "\\\\");
    value = replace(value, "\"", "\\\"");
    value = replace(value, "\n", "\\n");
    value = replace(value, "\r", "\\r");
    value = replace(value, "\t", "\\t");
    return "\"" + value + "\"";
}

function squaredAreaUnit(unit) {
	unit = trim(unit);

	if (unit == "") {
        return "px";
    }
	
    if (unit=="pixel" || unit=="pixels" || unit=="px" || unit=="") {
        return "px";
    }
    
    if (unit=="um" || unit=="µm" || unit=="μm" || unit=="micron" || unit=="microns") {
    //if (unit=="um" || unit=="um2"|| unit=="micron" || unit=="microns") {
        return "um2";
    }
    
    return unit + "2";
}

function checkSpatialCalibration(title, expectedUnit, expectedWidth, expectedHeight) {
    selectImage(title);
    getPixelSize(u, w, h);
    
    print("Image: " + title);
	print("Actual unit: [" + u + "]");
	print("Expected unit: [" + expectedUnit + "]");

    actualAreaUnit = squaredAreaUnit(u);
    expectedAreaUnit = squaredAreaUnit(expectedUnit);

    if (actualAreaUnit != expectedAreaUnit) {
        exit("Spatial calibration unit mismatch: " + title + " - " + actualAreaUnit + " vs. " + expectedAreaUnit);
    }

    if (abs(w-expectedWidth) > 1e-9*maxOf(abs(w), abs(expectedWidth))) {
        exit("Pixel width mismatch: " + title);
    }

    if (abs(h-expectedHeight) > 1e-9*maxOf(abs(h), abs(expectedHeight))) {
        exit("Pixel height mismatch: " + title);
    }
}

// Open an individual ROI on the active image, not in the ROI Manager.
function loadSelection(roiPath) {
    run("Select None");
    originalID = getImageID();
    open(roiPath);
    if (getImageID()!=originalID || selectionType()==-1) {
        exit("Could not load ROI on the active image: " + roiPath);
    }
}

function checkPlane(title, expectedW, expectedH) {
    selectImage(title);
    getDimensions(actualW, actualH, actualC, actualZ, actualT);
    if (actualW!=expectedW || actualH!=expectedH || actualC!=1 || actualZ!=1 || actualT!=1) {
        exit("Invalid plane or dimension mismatch: " + title);
    }
}
