"""Non-destructive TIFF metadata distribution; optionally attach reviewed cell identities."""
from pathlib import Path
import argparse, json, re, shutil, hashlib
import numpy as np
import tifffile
from experiment_cell_tracking import validate, key, PAT, sha
TAG=65000

def export(src,dst,record):
    """Preserve supported single-page TIFF metadata and verify the decoded pixels and tags."""
    if dst.exists():raise FileExistsError(dst)
    tmp=dst.with_suffix(dst.suffix+'.tmp')
    try:
        with tifffile.TiffFile(src) as t:
            if len(t.pages)!=1:raise ValueError(f'Expected single-page TIFF: {src}')
            p=t.pages[0];arr=p.asarray();kwargs=dict(photometric=p.photometric,metadata=None,description=p.description or None)
            if p.colormap is not None:kwargs['colormap']=p.colormap
            if 282 in p.tags and 283 in p.tags:
                kwargs['resolution']=(p.tags[282].value,p.tags[283].value)
                if 296 in p.tags:kwargs['resolutionunit']=p.tags[296].value
            if p.extrasamples:kwargs['extrasamples']=p.extrasamples
            if p.planarconfig:kwargs['planarconfig']=p.planarconfig
            payload=json.dumps({'FPRM':record},ensure_ascii=True,allow_nan=False)
            tags=[(TAG,'s',0,payload,False)]
            for code in (50838,50839,274,305,306,315,34675):
                if code in p.tags and code!=305:
                    tag=p.tags[code];tags.append((code,tag.dtype,tag.count,tag.value,False))
            tifffile.imwrite(tmp,arr,extratags=tags,**kwargs)
            with tifffile.TiffFile(tmp) as check:
                q=check.pages[0]
                if not np.array_equal(arr,q.asarray(),equal_nan=True) or arr.dtype!=q.asarray().dtype:raise RuntimeError('Pixel verification failed')
                if json.loads(q.tags[TAG].value)!=json.loads(payload):raise RuntimeError('Metadata verification failed')
                for code in (270,282,283,296,320,50838,50839,274,306,315,34675):
                    if code in p.tags:
                        if code not in q.tags:raise RuntimeError(f'Tag {code} lost in {src.name}')
                        a,b=p.tags[code].value,q.tags[code].value
                        if code in (282,283):
                            same=np.isclose(a[0]/a[1],b[0]/b[1],rtol=1e-9,atol=0)
                        elif isinstance(a,dict):same=repr(a)==repr(b)
                        else:same=np.array_equal(a,b)
                        if not same:raise RuntimeError(f'Tag {code} changed in {src.name}')
        tmp.replace(dst)
    finally:
        if tmp.exists():tmp.unlink()

def distribute(folder,manifest=None,without_tracking=False):
    folder=Path(folder); mp=Path(manifest) if manifest else folder/'experiment_cell_ids.json';md=None
    if not without_tracking and mp.exists():
        md=json.loads(mp.read_text(encoding='utf-8-sig'));validate(folder,md,True);digest=sha(mp)
    elif manifest and not without_tracking:raise FileNotFoundError(mp)
    fmap={f['basename']:f for f in md['frames']} if md else {}
    images=sorted(p for p in folder.glob('I_*') if p.suffix.lower() in ('.tif','.tiff'))
    if not images:raise ValueError('No intensity images')
    if md:
        missing=[p.name for p in images if PAT.fullmatch(p.name) and p.stem[2:] not in fmap]
        if missing:raise ValueError('Accepted manifest omits multidimensional images: '+', '.join(missing))
    out=folder/'MetadataEmbedded';i=1
    while out.exists():i+=1;out=folder/f'MetadataEmbedded_{i}'
    out.mkdir(); complete_records=[]
    def read(name):
        p=folder/name;return json.loads(p.read_text(encoding='utf-8-sig')) if p.is_file() else None
    try:
        for image in images:
            b=image.stem[2:];base=dict(basename=b,experiment=read('metadata.json'),cell_segmentation=read(f'FPRM_Step2_Metadata_{b}.json'),mitochondrial_segmentation=read(f'FPRM_Step3_MitoPredictionMetadata_{b}.json'),compartment_generation=read(f'FPRM_Step3_Metadata_{b}.json'))
            if b in fmap:
                f=fmap[b]
                roi_suffix='' if f.get('roi') is None else f'_roi{f["roi"]}'
                territory_key=f'{f["dataset"]}_t{f["t"]}{roi_suffix}'
                base['tracking_projection']=read(f'FPRM_TrackingProjectionMetadata_{territory_key}.json')
                base['tracking_territory_segmentation']=read(f'FPRM_TrackingTerritoriesMetadata_{territory_key}.json')
                object_ids=sorted({
                    v for v in f.get('reconstruction_ids', {}).values()
                    if v is not None
                })
                base['experiment_cell_identity']=dict(
                    manifest=mp.name, manifest_sha256=digest,
                    reviewer=md.get('reviewer'), reviewed_at=md.get('reviewed_at'),
                    schema_version=md['schema_version'], frame=f,
                    reconstruction_provenance=md.get('reconstruction_provenance'),
                    object_tracks={oid: md.get('object_tracks', {}).get(oid) for oid in object_ids},
                    lineage=[x for x in md.get('lineage',[]) if key(x)==key(f)],
                    events=[x for x in md.get('events',[]) if key(x)==key(f)])
            for prefix in ('FPRM_Step2_CellLabels_','FPRM_Step3_MitoPrediction_','FPRM_Step3_CellMask_','FPRM_Step3_MitoMask_','FPRM_Step3_CytoMask_','FPRM_Step3_SegmentationReview_'):
                p=folder/(prefix+b+'.tif')
                if p.is_file():export(p,out/p.name,base)
            prefix='FPRM_Step4_AnalysisMetadata_'+b;found=False
            for p in sorted(folder.glob(prefix+'*.json')):
                suffix=p.stem[len(prefix):]
                if suffix and not re.fullmatch(r'_[2-9][0-9]*|_1[0-9]+',suffix):continue
                analysis=read(p.name)
                if analysis.get('basename')!=b or analysis.get('run_suffix')!=suffix:continue
                record={**base,'analysis':analysis};found=True
                for kind,ext in [('CellID','.tif'),('SP','.tiff'),('FreeNADH','.tif'),('FreeNADH_Colormapped','.tif')]:
                    src=folder/f'FPRM_Step4_{kind}_{b}{suffix}{ext}'
                    if not src.is_file():raise FileNotFoundError(src)
                    export(src,out/src.name,record)
                name=f'FPRM_CompleteMetadata_{b}{suffix}.json';(out/name).write_text(json.dumps(record,indent=2,allow_nan=False),encoding='utf-8');complete_records.append(name)
            if not found:
                name=f'FPRM_CompleteMetadata_{b}.json';(out/name).write_text(json.dumps(base,indent=2,allow_nan=False),encoding='utf-8');complete_records.append(name)
        if md:shutil.copy2(mp,out/'experiment_cell_ids.json')
        # Preserve legacy root-sidecar convention on first publication; never overwrite older records.
        for name in complete_records:
            if not (folder/name).exists():shutil.copy2(out/name,folder/name)
        print(f'Metadata publication: {out}');return out
    except Exception:
        shutil.rmtree(out);raise

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',nargs='?',type=Path);p.add_argument('--manifest',type=Path);p.add_argument('--without-tracking',action='store_true');a=p.parse_args();folder=a.folder
    if folder is None:
        from tkinter import Tk,filedialog,messagebox
        root=Tk();root.withdraw()
        try:
            selected=filedialog.askdirectory(title='Select experiment directory')
            if not selected:return
            folder=Path(selected)
            matches=[PAT.fullmatch(x.name) for x in folder.glob('I_*')];matches=[m for m in matches if m]
            multi=any(int(m[2])>0 for m in matches) and any(int(m[3])>0 for m in matches)
            if multi and not (folder/'experiment_cell_ids.json').exists() and not a.without_tracking:
                if messagebox.askyesno('Experiment tracking','No accepted cell identity manifest. Publish metadata without tracking? Select No to run tracking and review first.') is False:return
                a.without_tracking=True
        finally:root.destroy()
    if not a.without_tracking and not a.manifest and not (folder/'experiment_cell_ids.json').exists():
        groups={}
        for x in folder.glob('I_*'):
            m=PAT.fullmatch(x.name)
            if m:groups.setdefault((m[1],m[4]),set()).add((int(m[2]),int(m[3])))
        if any(len({t for t,z in v})>1 and len({z for t,z in v})>1 for v in groups.values()):
            p.error('Multidimensional dataset has no accepted manifest. Run tracking/review, or explicitly pass --without-tracking.')
        print('No accepted tracking manifest found. Publishing without cell identities.')
    distribute(folder,a.manifest,a.without_tracking)
if __name__=='__main__':main()
