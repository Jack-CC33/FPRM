// Run in a fresh Fiji session. Creates a small synthetic example in memory.
// Verify signed float values and 8-bit display values without GUI-dependent arithmetic.
setBatchMode(true);
newImage("SP_raw_values", "32-bit black", 8, 6, 1);
newImage("RelativeFreeNADH_raw_values", "32-bit black", 8, 6, 1);
newImage("RelativeFreeNADH_colormapped", "8-bit black", 8, 6, 1);
newImage("Test mask", "8-bit black", 8, 6, 1);
setPixel(1, 1, 1);
setPixel(2, 1, 1);
setPixel(5, 3, 1);
setPixel(7, 5, 1); // Outside both ROIs: must remain zero.
makeRectangle(0, 0, 4, 3);
paintSelectedCompartment(0.624123456, 0.373456789, 159);
selectImage("Test mask");
makeRectangle(4, 2, 3, 3);
paintSelectedCompartment(0.429123456, -0.058123456, 0);
checkMap("SP_raw_values", 32, 0.624123456, 0.429123456);
checkMap("RelativeFreeNADH_raw_values", 32, 0.373456789, -0.058123456);
checkMap("RelativeFreeNADH_colormapped", 8, 159, 0);
// Check TIFF round trip with unique temporary files.
testDir = getDirectory("temp") + "FPRM_map_test_" + d2s(getTime(),0) + File.separator;
File.makeDirectory(testDir);
mapNames = newArray("SP_raw_values", "RelativeFreeNADH_raw_values", "RelativeFreeNADH_colormapped");
for (jj=0; jj<mapNames.length; jj++) {
    selectImage(mapNames[jj]);
    saveAs("Tiff", testDir+mapNames[jj]+".tif");
    close();
}
for (jj=0; jj<mapNames.length; jj++) {
    open(testDir+mapNames[jj]+".tif");
    rename(mapNames[jj]);
}
checkMap("SP_raw_values", 32, 0.624123456, 0.429123456);
checkMap("RelativeFreeNADH_raw_values", 32, 0.373456789, -0.058123456);
checkMap("RelativeFreeNADH_colormapped", 8, 159, 0);
print("FPRM_MAP_TEST_PASSED: " + testDir);
setBatchMode(false);

function checkMap(title, depth, firstValue, secondValue) {
    selectImage(title);
    if (bitDepth()!=depth) {
        exit("Incorrect bit depth: " + title);
    }
    for (ty=0; ty<6; ty++) {
        for (tx=0; tx<8; tx++) {
            expected = 0;
            if (ty==1 && (tx==1 || tx==2)) {
                expected = firstValue;
            }
            if (ty==3 && tx==5) {
                expected = secondValue;
            }
            if (abs(getPixel(tx,ty)-expected)>0.000001) {
                exit("Incorrect map pixel in " + title + " at " + tx + "," + ty);
            }
        }
    }
}

// Paint the selected ROI intersected with the active compartment mask.
// Numeric setPixel calls work without macro-option variable substitution.
// Keep the original sum-of-ROI contributions convention for overlapping ROIs.
function paintSelectedCompartment(spValue, freeValue, grayValue) {
    if (selectionType()==-1) {
        exit("Map generation requires a cell ROI selection.");
    }
    getSelectionBounds(bx, by, bw, bh);
    mapWidth = getWidth();
    mapHeight = getHeight();
    x0 = maxOf(0, bx);
    y0 = maxOf(0, by);
    x1 = minOf(mapWidth, bx+bw);
    y1 = minOf(mapHeight, by+bh);
    positions = newArray(maxOf(0, x1-x0)*maxOf(0, y1-y0));
    nPositions = 0;
    for (yy=y0; yy<y1; yy++) {
        for (xx=x0; xx<x1; xx++) {
            if (selectionContains(xx, yy) && getPixel(xx, yy)>0) {
                positions[nPositions] = yy*mapWidth+xx;
                nPositions++;
            }
        }
    }
    run("Select None");
    selectImage("SP_raw_values");
    for (ii=0; ii<nPositions; ii++) {
        yy = floor(positions[ii]/mapWidth);
        xx = positions[ii]-yy*mapWidth;
        setPixel(xx, yy, getPixel(xx, yy)+spValue);
    }
    selectImage("RelativeFreeNADH_raw_values");
    for (ii=0; ii<nPositions; ii++) {
        yy = floor(positions[ii]/mapWidth);
        xx = positions[ii]-yy*mapWidth;
        setPixel(xx, yy, getPixel(xx, yy)+freeValue);
    }
    selectImage("RelativeFreeNADH_colormapped");
    for (ii=0; ii<nPositions; ii++) {
        yy = floor(positions[ii]/mapWidth);
        xx = positions[ii]-yy*mapWidth;
        setPixel(xx, yy, minOf(255, maxOf(0, getPixel(xx, yy)+grayValue)));
    }
}
