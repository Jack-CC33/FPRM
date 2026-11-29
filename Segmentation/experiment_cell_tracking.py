"""Propose and validate cell identities across Z and T; never changes source images."""
import argparse, hashlib, json, re, zipfile, struct
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import tifffile
from scipy.optimize import linear_sum_assignment
from scipy.ndimage import shift
from skimage.registration import phase_cross_correlation
from skimage.draw import polygon

PAT = re.compile(r'I_(.+)_t(\d+)_z(\d+)(?:_roi(\d+))?\.tiff?$', re.I)
def now(): return datetime.now(timezone.utc).isoformat()
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(path, md, replace=False):
    path=Path(path)
    if path.exists() and not replace: raise FileExistsError(path)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(md,indent=2,allow_nan=False),encoding='utf-8'); tmp.replace(path)
def label_path(folder,b): return Path(folder)/f'FPRM_Step2_CellLabels_{b}.tif'
def key(f): return f['dataset'],f.get('roi')
def labels(p):
    a=tifffile.imread(p)
    if a.ndim!=2 or a.dtype.kind not in 'iu' or np.any(a<0): raise ValueError(f'Invalid labels: {p}')
    return a

def verify_roi_mapping(folder,b,a):
    """Conservative ROI ZIP entry-order crosswalk; only simple supported polygon types.
    Polygon fill is used to identify labels, not to calculate scientific areas.
    """
    p=Path(folder)/f'FPRM_Step2_CellSegmentationOutlines_{b}_rois.zip'
    if not p.exists():return {'roi_mapping_status':'ZIP absent'}
    record={'roi_zip_sha256':sha(p),'roi_mapping_status':'unverified'}
    try:
        mapping={};scores={}; names=[]
        with zipfile.ZipFile(p) as z:
            for info in z.infolist():
                if info.is_dir() or not info.filename.lower().endswith('.roi'):continue
                data=z.read(info);idx=str(len(names));names.append(info.filename)
                if len(data)<64 or data[:4]!=b'Iout' or data[6] not in (0,7,8):raise ValueError('Unsupported ROI type')
                top,left=struct.unpack_from('>hh',data,8);n=struct.unpack_from('>H',data,16)[0];opt=struct.unpack_from('>H',data,50)[0]
                if n<3 or len(data)<64+4*n:raise ValueError('Unsupported coordinate count')
                if opt&128:
                    if len(data)<64+12*n:raise ValueError('Truncated subpixel polygon')
                    x=np.frombuffer(data,dtype='>f4',count=n,offset=64+4*n);y=np.frombuffer(data,dtype='>f4',count=n,offset=64+8*n)
                else:
                    x=np.frombuffer(data,dtype='>u2',count=n,offset=64).astype(float)+left;y=np.frombuffer(data,dtype='>u2',count=n,offset=64+2*n).astype(float)+top
                rr,cc=polygon(y,x,shape=a.shape); ids,counts=np.unique(a[rr,cc],return_counts=True);valid=ids>0
                if not valid.any():raise ValueError('ROI has no label overlap')
                idx_best=np.argmax(counts[valid]);lab=int(ids[valid][idx_best]);inter=int(counts[valid][idx_best]);iou=inter/(len(rr)+int((a==lab).sum())-inter)
                purity=inter/max(1,len(rr)); coverage=inter/max(1,int((a==lab).sum()))
                if min(purity,coverage)<.80 or lab in mapping.values():raise ValueError('Ambiguous ROI correspondence')
                mapping[idx]=lab;scores[idx]={'iou':float(iou),'roi_purity':float(purity),'label_coverage':float(coverage)}
        if set(mapping.values())!={int(i) for i in np.unique(a) if i}:raise ValueError('Not a complete one-to-one crosswalk')
        record.update(roi_mapping_status='verified_by_polygon_overlap',roi_index_to_label=mapping,roi_mapping_scores=scores,roi_entry_order=names)
    except (ValueError,struct.error,zipfile.BadZipFile,IndexError) as e:record.update(roi_mapping_reason=str(e))
    return record

def acquisition_info(folder,b):
    """Read exported ImageJ/Bio-Formats calibration; absent fields stay null."""
    out={}
    for pre in ('I','P','TX'):
        p=Path(folder)/f'{pre}_{b}.tif'
        if not p.exists():continue
        with tifffile.TiffFile(p) as tif:
            md=tif.imagej_metadata or {}; info=md.get('Info',''); page=tif.pages[0]
            if str(md.get('unit','')).lower() in ('micron','microns','um','µm','μm') and 282 in page.tags and 283 in page.tags:
                vals=[page.tags[c].value for c in (282,283)]
                if all(v[0]>0 for v in vals):out['xy_um']=[v[1]/v[0] for v in vals]
            if md.get('finterval',0)>0:out['time_interval_s']=float(md['finterval'])
            if isinstance(info,str):
                for field,pat in [('nt',r'^Information\|Image\|SizeT = (.+)$'),('nz',r'^Information\|Image\|SizeZ = (.+)$'),('z_step_um',r'^Information\|Image\|Z\|Interval\|Increment = (.+)$'),('plane_interval_s',r'^Information\|Image\|Channel\|LaserScanInfo\|FrameTime #1 = (.+)$'),('z_start_um',r'^Information\|Image\|Z\|Interval\|Start = (.+)$')]:
                    m=re.search(pat,info,re.M)
                    if m:
                        try:out[field]=int(m[1]) if field in ('nt','nz') else float(m[1])
                        except ValueError:pass
            if md.get('Labels') and 'source_plane_label' not in out:out['source_plane_label']=str(md['Labels'])
    return out

def discover(folder,nt=None,nz=None):
    groups={}
    for p in sorted(Path(folder).glob('I_*')):
        m=PAT.fullmatch(p.name)
        if not m: continue
        d,t,z,r=m.groups(); k=(d,None if r is None else int(r)); tz=int(t),int(z)
        if tz in groups.setdefault(k,{}): raise ValueError(f'Duplicate coordinate {p}')
        groups[k][tz]=p
    if not groups: raise ValueError('No I_*_tN_zN[_roiN].tif files')
    md=dict(schema_version='1.0',status='draft',created_at=now(),datasets=[],frames=[],lineage=[],events=[])
    for (d,r),obs in groups.items():
        acq=acquisition_info(folder,next(iter(obs.values())).stem[2:]); T=nt if nt is not None else acq.get('nt',max(t for t,z in obs)+1); Z=nz if nz is not None else acq.get('nz',max(z for t,z in obs)+1)
        if T<1 or Z<1 or any(t>=T or z>=Z for t,z in obs): raise ValueError('Invalid declared grid')
        md['datasets'].append(dict(dataset=d,roi=r,timepoints=list(range(T)),z_positions=list(range(Z)),acquisition=acq,grid_source={'T':'explicit' if nt is not None else 'metadata' if 'nt' in acq else 'observed maximum','Z':'explicit' if nz is not None else 'metadata' if 'nz' in acq else 'observed maximum'}))
        for t in range(T):
            for z in range(Z):
                b=f'{d}_t{t}_z{z}'+('' if r is None else f'_roi{r}')
                f=dict(dataset=d,roi=r,t=t,z=z,basename=b,flags=[],notes='',status='unreviewed')
                p=label_path(folder,b)
                if 'z_step_um' in acq:f['nominal_z_um']=acq.get('z_start_um',0.)+z*acq['z_step_um']
                if 'time_interval_s' in acq:f['nominal_t_s']=t*acq['time_interval_s']
                if (t,z) not in obs: f.update(status='missing',reason='I image absent; verify acquisition grid')
                elif not p.exists(): f.update(reason='Cellpose labels missing',image_file=obs[t,z].name)
                else:
                    if obs[t,z].stem[2:]!=b: raise ValueError(f'Noncanonical basename: {obs[t,z]}')
                    a=labels(p); f.update(cells={str(int(i)):None for i in np.unique(a) if i},cell_labels_sha256=sha(p),image_file=obs[t,z].name);f.update(verify_roi_mapping(folder,b,a))
                md['frames'].append(f)
    return md

def overlap(a,b):
    inter=np.count_nonzero(a&b); na=np.count_nonzero(a); nb=np.count_nonzero(b)
    return inter/max(1,na+nb-inter),inter/max(1,min(na,nb))
def centroid(a,spacing): return np.argwhere(a).mean(0)*spacing

def cost(a,b,spacing,gate,temporal=False):
    dist=np.linalg.norm(centroid(a,spacing)-centroid(b,spacing)); i,c=overlap(a,b)
    if dist>gate: return 10.
    proj=overlap(a.any(0),b.any(0))[0] if temporal else i
    size=min(a.sum(),b.sum())/max(a.sum(),b.sum())
    return float(.30*(1-i)+.25*(1-c)+.20*dist/gate+.15*(1-proj)+.10*(1-size))

def assign(A,B,spacing,gate,temporal=False,penalties=None,prior=None,gaps=None,return_matrix=False):
    """Explicit unmatched dummy columns; cost and ambiguity, optional motion prior."""
    n,m=len(A),len(B)
    mat=np.full((n,m),10.)
    if n and m:
        cent_a=[centroid(a,spacing) for a in A];cent_b=[centroid(b,spacing) for b in B]
        sizes_a=[int(a.sum()) for a in A];sizes_b=[int(b.sum()) for b in B]
        projections_a=[a.any(0) for a in A] if temporal else None
        projections_b=[b.any(0) for b in B] if temporal else None
        for i,a in enumerate(A):
            g=gate*(1 if gaps is None else gaps[i]); origin=cent_a[i];prediction=None if prior is None else prior[i]
            for j,b in enumerate(B):
                dist=np.linalg.norm(origin-cent_b[j]);pred_dist=dist if prediction is None else np.linalg.norm(prediction-cent_b[j]);effective=min(dist,pred_dist)
                if effective>g:continue
                inter=int(np.count_nonzero(a&b));na,nb=sizes_a[i],sizes_b[j];iou=inter/(na+nb-inter);cont=inter/min(na,nb);proj=overlap(projections_a[i],projections_b[j])[0] if temporal else iou
                size=min(na,nb)/max(na,nb)
                mat[i,j]=.30*(1-iou)+.25*(1-cont)+.20*(.7*effective+.3*min(g,pred_dist))/g+.15*(1-proj)+.10*(1-size)+(0 if penalties is None else penalties[i])
                # Allow a very close, size-consistent nonoverlapping candidate, but flag it for review.
                if temporal and inter==0 and effective<.35*g and size>.55:
                    mat[i,j]=min(mat[i,j],.56+.10*effective/g+.07*(1-size)+(0 if penalties is None else penalties[i]))
    matches={};flags={}
    if n and m:
        aug=np.concatenate([mat,np.full((n,n),.72)],axis=1);rr,cc=linear_sum_assignment(aug)
        for i,j in zip(rr,cc):
            if j<m and mat[i,j]<.72:
                matches[j]=(i,float(mat[i,j]));alternatives=np.delete(mat[:,j],i);others=np.delete(mat[i],j)
                if mat[i,j]>.52 or any(x<mat[i,j]+.12 for x in np.r_[alternatives,others]):flags[j]='ambiguous_match'
    return (matches,flags,mat) if return_matrix else (matches,flags)

def estimate_registration(folder,frames,arrays,shape,Z,enabled=True):
    """Absolute shifts to first complete stack, for matching only. TX preferred if complete."""
    result={}; stacks={}; channel='TX'
    ts=sorted({f['t'] for f in frames})
    for ch in ('TX','I'):
        stacks={}
        for t in ts:
            fs=[f for f in frames if f['t']==t]
            paths=[Path(folder)/(ch+'_'+f['basename']+'.tif') for f in fs]
            if len(paths)==Z and all(p.is_file() for p in paths):
                v=np.stack([tifffile.imread(p) for p in paths]).astype(np.float32)
                if v.shape==(Z,*shape): stacks[t]=v
        if len(stacks)>=2 or ch=='I':channel=ch;break
    ref=min(stacks) if stacks else None
    for t in ts:
        record=dict(shift_zyx=[0.,0.,0.],channel=channel,reference_t=ref,status='disabled' if not enabled else 'unavailable')
        if enabled and t in stacks and ref is not None:
            if t==ref:record.update(status='reference')
            else:
                a,b=stacks[ref],stacks[t]
                try:
                    xy,_,_=phase_cross_correlation(a.max(0),b.max(0),upsample_factor=1,normalization=None)
                    aligned=shift(b,(0,*xy),order=0,mode='constant',prefilter=False)
                    dz,_,_=phase_cross_correlation(a.mean((1,2)),aligned.mean((1,2)),upsample_factor=1,normalization=None)
                    s=np.array([dz[0],*xy]); moved=shift(b,s,order=0,mode='constant',prefilter=False)
                    good=(moved!=0)&(a!=0); corr=float(np.corrcoef(a[good],moved[good])[0,1]) if good.sum()>10 else 0.
                    if np.isfinite(corr) and corr>.25 and abs(s[0])<Z/2 and np.all(np.abs(s[1:])<np.array(shape)/3):record.update(shift_zyx=s.tolist(),status='estimated',correlation=corr)
                    else:record.update(status='low_confidence')
                except (ValueError,FloatingPointError):record.update(status='low_confidence')
        result[t]=record
    return result

def seed_reconstruction_from_territories(folder, md, minimum_overlap=0.20):
    """Seed per-timepoint 3D reconstruction groups from Cellpose MIP territories.

    Each local 2D label is assigned to the territory with greatest pixel overlap.
    The assignment is only a proposal; the reviewer can regroup labels freely.
    """
    folder = Path(folder)
    object_votes = {}
    for spec in md["datasets"]:
        d, roi = spec["dataset"], spec.get("roi")
        roi_suffix = "" if roi is None else f"_roi{roi}"
        for t in spec["timepoints"]:
            territory_path = folder / f"FPRM_TrackingTerritories_{d}_t{t}{roi_suffix}.tif"
            territory = None
            territory_sha = None
            if territory_path.is_file():
                territory = labels(territory_path)
                territory_sha = sha(territory_path)
            for f in [x for x in md["frames"] if key(x) == (d, roi) and x["t"] == t and "cells" in x]:
                local = labels(label_path(folder, f["basename"]))
                reconstruction = {}
                territory_map = {}
                proposed = f.get("proposed_cells", {})
                for label in f["cells"]:
                    mask = local == int(label)
                    territory_id = None
                    if territory is not None:
                        if territory.shape != local.shape:
                            raise ValueError(f"Territory projection shape mismatch: {territory_path}")
                        ids, counts = np.unique(territory[mask], return_counts=True)
                        valid = ids > 0
                        if valid.any():
                            j = int(np.argmax(counts[valid]))
                            candidate = int(ids[valid][j])
                            fraction = float(counts[valid][j] / max(1, mask.sum()))
                            if fraction >= minimum_overlap:
                                territory_id = candidate
                    if territory_id is not None:
                        object_id = f"{d}_roi{roi if roi is not None else 'none'}_T{t:03d}_R{territory_id:04d}"
                    else:
                        # Preserve an existing Z/T proposal when no territory supports this label.
                        guess = proposed.get(label)
                        if guess:
                            object_id = f"{d}_roi{roi if roi is not None else 'none'}_T{t:03d}_{guess}"
                        else:
                            object_id = f"{d}_roi{roi if roi is not None else 'none'}_T{t:03d}_U_z{f['z']:03d}_l{int(label):04d}"
                    reconstruction[label] = object_id
                    territory_map[label] = territory_id
                    guess = proposed.get(label)
                    if guess:
                        object_votes.setdefault((d, roi, object_id), []).append(guess)
                f["reconstruction_ids"] = reconstruction
                f["territory_ids"] = territory_map
                f["territory_projection"] = territory_path.name if territory is not None else None
                f["territory_projection_sha256"] = territory_sha
                f["reconstruction_status"] = "territory_seeded" if territory is not None else "tracking_guess_seeded"
    md["object_tracks"] = {}
    md["reconstruction_provenance"] = {
        "method": "Cellpose maximum-intensity Z projection territories with per-label overlap",
        "minimum_label_overlap_fraction": minimum_overlap,
        "manual_review_required": True,
    }
    for (dataset, roi, object_id), votes in object_votes.items():
        if votes:
            values, counts = np.unique(votes, return_counts=True)
            best = str(values[int(np.argmax(counts))])
            md["object_tracks"][object_id] = best
            if len(values) > 1:
                md.setdefault("reconstruction_flags", []).append({
                    "dataset": dataset, "roi": roi, "object_id": object_id,
                    "reason": "projection territory combines conflicting temporal proposals",
                    "proposed_ids": [str(x) for x in values],
                })
    # Synchronize the per-label persistent-ID suggestions to each reconstructed object.
    for f in md["frames"]:
        for label, object_id in f.get("reconstruction_ids", {}).items():
            suggested = md["object_tracks"].get(object_id)
            if suggested is not None:
                f["cells"][label] = suggested
                f.setdefault("proposed_cells", {})[label] = suggested
    return md


def propose(folder,nt=None,nz=None,xy=None,zstep=None,z_gate=12.,t_gate=20.,z_gap=1,t_gap=1,register=True,interval=None,plane_interval=None,max_speed=None):
    if any(v is not None and (not np.isfinite(v) or v<=0) for v in (xy,zstep,z_gate,t_gate,interval,plane_interval)) or min(z_gap,t_gap)<0:raise ValueError('Positive finite physical settings required')
    if max_speed is not None and (not np.isfinite(max_speed) or max_speed<=0):raise ValueError('Positive maximum speed required')
    input_xy,input_z=xy,zstep; md=discover(folder,nt,nz); md['parameters']=dict(xy_um=xy,z_step_um=zstep,z_gate_um=z_gate,t_gate_um=t_gate,z_gap=z_gap,t_gap=t_gap,registration=register,time_interval_s=interval,plane_interval_s=plane_interval,max_speed_um_min=max_speed)
    md['registration']=[];md['proposal_provenance']={'script':Path(__file__).name,'script_sha256':sha(__file__),'numpy_version':np.__version__,'tifffile_version':tifffile.__version__}; next_id=1
    for spec in md['datasets']:
        fs=[f for f in md['frames'] if key(f)==key(spec)]; arrays={f['basename']:labels(label_path(folder,f['basename'])) for f in fs if 'cells' in f}
        if not arrays:continue
        shape=next(iter(arrays.values())).shape
        acq=spec.get('acquisition',{});xy=input_xy if input_xy is not None else (acq.get('xy_um') or [None])[0];zstep=input_z if input_z is not None else acq.get('z_step_um')
        if xy is None or zstep is None or min(xy,zstep)<=0:raise ValueError('No usable XY/Z calibration; provide --xy-um and --z-um')
        spec['tracking_spacing_um_zyx']=[zstep,xy,xy]
        spec['tracking_time_interval_s']=interval if interval is not None else acq.get('time_interval_s')
        spec['tracking_plane_interval_s']=plane_interval if plane_interval is not None else acq.get('plane_interval_s')
        gate_t=t_gate
        if max_speed is not None:
            if not spec['tracking_time_interval_s']:raise ValueError('--max-speed-um-min requires a known time interval')
            gate_t=max_speed*spec['tracking_time_interval_s']/60
        spec['tracking_t_gate_um_per_interval']=gate_t
        if 'xy_um' in acq and not np.allclose(acq['xy_um'],[xy,xy],rtol=.02):raise ValueError(f'XY spacing differs from metadata in {spec["dataset"]}; specify correct spacing')
        if 'z_step_um' in acq and not np.isclose(acq['z_step_um'],zstep,rtol=.02):raise ValueError(f'Z spacing differs from metadata in {spec["dataset"]}; specify correct spacing')
        if any(a.shape!=shape for a in arrays.values()):raise ValueError('Shape mismatch within FOV')
        Z=len(spec['z_positions']); regs=estimate_registration(folder,fs,arrays,shape,Z,register)
        md['registration'].extend(dict(dataset=spec['dataset'],roi=spec['roi'],t=t,**r) for t,r in regs.items())
        active={}; history={}
        for t in spec['timepoints']:
            objects={}; last={}; local=0
            for f in [f for f in fs if f['t']==t and 'cells' in f]:
                z=f['z']; a=arrays[f['basename']]; ids=list(f['cells']); B=[a==int(i) for i in ids]
                cand=[i for i,v in last.items() if 0<z-v[0]<=z_gap+1]; A=[last[i][1] for i in cand]
                matches,flags=assign(A,B,np.array([xy,xy]),z_gate,penalties=[.12*(z-last[i][0]-1) for i in cand]); f['z_links']={}
                for j,(lab,mask) in enumerate(zip(ids,B)):
                    if j in matches:
                        k,c=matches[j]; obj=cand[k]; gap=z-last[obj][0]-1; f['z_links'][lab]=dict(cost=c,gap=gap)
                        if gap:f['flags'].append(f'label {lab}: Z gap')
                        if j in flags:f['flags'].append(f'label {lab}: {flags[j]} in Z')
                    else:local+=1;obj=local
                    if A and any(overlap(a0,mask)[1]>.25 for a0 in A) and j not in matches:f['flags'].append(f'label {lab}: possible Z split/merge')
                    objects.setdefault(obj,[]).append((f,lab,mask));last[obj]=(z,mask)
            obj_ids=list(objects); vols=[]
            for obj in obj_ids:
                v=np.zeros((Z,*shape),bool)
                for f,lab,m in objects[obj]:v[f['z']]=m
                moved=shift(v,regs[t]['shift_zyx'],order=0,mode='constant',prefilter=False)
                if not moved.any():
                    for f,lab,m in objects[obj]:f['flags'].append(f'label {lab}: registered object outside image; raw geometry used')
                vols.append(moved if moved.any() else v)
            cand=[i for i,v in active.items() if 0<t-v[0]<=t_gap+1]; A=[active[i][1] for i in cand]
            spacing=np.array([zstep,xy,xy]);prior=[]
            for cid in cand:
                h=history.get(cid,[]);pred=None
                if len(h)==2:
                    (t0,c0),(t1,c1)=h;pred=c1+(c1-c0)*(t-t1)/(t1-t0)
                prior.append(pred)
            matches,flags,mat=assign(A,vols,spacing,gate_t,True,[.12*(t-active[i][0]-1) for i in cand],prior,[t-active[i][0] for i in cand],True);current=set()
            for j,obj in enumerate(obj_ids):
                if j in matches:k,c=matches[j];cid=cand[k];gap=t-active[cid][0]-1
                else:cid=f'C{next_id:05d}';next_id+=1;c=None;gap=0
                current.add(cid)
                # Multiple plausible descendants or ancestors are review candidates, not automatic divisions.
                plausible=[cand[i] for i in range(len(cand)) if mat[i,j]<.72]
                branch=any(np.count_nonzero(mat[i]<.72)>1 for i in range(len(cand)) if mat[i,j]<.72)
                for f,lab,m in objects[obj]:
                    f['cells'][lab]=cid; f.setdefault('proposed_cells',{})[lab]=cid; f.setdefault('t_links',{})[lab]=dict(cost=c,gap=gap,candidates=plausible)
                    if j in flags or len(plausible)>1 or branch:f['flags'].append(f'label {lab}: possible split/merge or ambiguous T link')
                    if gap:f['flags'].append(f'label {lab}: T gap')
                    if register and regs[t]['status'] not in ('reference','estimated'):f['flags'].append('registration unavailable/low confidence')
                    if t>0 and c is None:f['flags'].append(f'label {lab}: new/unmatched track')
                active[cid]=(t,vols[j]);history[cid]=(history.get(cid,[])+[(t,centroid(vols[j],spacing))])[-2:]
            for cid in cand:
                if cid not in current and active[cid][0]==t-1:
                    md['events'].append(dict(dataset=spec['dataset'],roi=spec['roi'],t=t,cell_id=cid,type='unmatched_disappearance',status='proposed'))
                    for f in fs:
                        if f['t']==t and 'cells' in f:f['flags'].append(f'{cid}: unmatched disappearance (check stack)');break
            active={cid:v for cid,v in active.items() if t-v[0]<=t_gap}
    seed_reconstruction_from_territories(folder, md)
    for f in md['frames']:f['flags']=sorted(set(f['flags']))
    return md

def validate(folder,md,accepted=False):
    if md.get('schema_version') not in ('1.0', '2.0') or (accepted and md.get('status')!='accepted'):raise ValueError('Expected accepted schema 1.0 manifest')
    expected={(s['dataset'],s.get('roi'),t,z) for s in md['datasets'] for t in s['timepoints'] for z in s['z_positions']}; seen=set()
    for f in md['frames']:
        k=(*key(f),f['t'],f['z']); b=f['basename']; canonical=f'{k[0]}_t{k[2]}_z{k[3]}'+('' if k[1] is None else f'_roi{k[1]}')
        if k not in expected or k in seen or b!=canonical or Path(b).name!=b:raise ValueError(f'Invalid frame {b}')
        seen.add(k); status=f['status']
        if status in ('missing','excluded'):
            if not f.get('reason'):raise ValueError(f'Reason required: {b}')
            if status=='missing' and any((Path(folder)/f'I_{b}{ext}').exists() for ext in ('.tif','.tiff')):raise ValueError(f'Previously missing frame now exists: {b}')
            if 'cell_labels_sha256' in f and sha(label_path(folder,b))!=f['cell_labels_sha256']:raise ValueError(f'Stale excluded frame labels: {b}')
            continue
        if accepted and status!='reviewed':raise ValueError(f'Unreviewed: {b}')
        if 'cells' not in f:raise ValueError(f'No labels: {b}')
        p=label_path(folder,b); a=labels(p)
        if 'roi_index_to_label' in f and sha(Path(folder)/f'FPRM_Step2_CellSegmentationOutlines_{b}_rois.zip')!=f['roi_zip_sha256']:raise ValueError(f'Stale ROI crosswalk: {b}')
        if sha(p)!=f['cell_labels_sha256'] or set(f['cells'])!={str(int(i)) for i in np.unique(a) if i}:raise ValueError(f'Stale label mapping: {b}')
        ids=[v for v in f['cells'].values() if v is not None]
        if any(not isinstance(v,str) or not v.strip() for v in ids):raise ValueError(f'Invalid cell ID: {b}')
        reconstruction=f.get('reconstruction_ids')
        if reconstruction is not None:
            if set(reconstruction)!=set(f['cells']) or any(v is not None and (not isinstance(v,str) or not v.strip()) for v in reconstruction.values()):
                raise ValueError(f'Invalid reconstruction-ID mapping: {b}')
            territories=f.get('territory_ids',{})
            if territories and set(territories)!=set(f['cells']):raise ValueError(f'Invalid territory-ID mapping: {b}')
    if seen!=expected:raise ValueError('Incomplete declared acquisition grid')
    if accepted:
        object_tracks=md.get('object_tracks',{})
        observed_objects={}
        for f in md['frames']:
            if f['status'] in ('missing', 'excluded'):
                continue
            if md.get('schema_version') == '2.0' and 'reconstruction_ids' not in f:
                raise ValueError(f'Missing 3D reconstruction mapping: {f["basename"]}')
            for label, object_id in f.get('reconstruction_ids',{}).items():
                cid=f.get('cells',{}).get(label)
                if object_id is None:
                    if cid is not None: raise ValueError(f'Excluded label has a track: {f["basename"]}, label {label}')
                    continue
                previous=observed_objects.setdefault(object_id,cid)
                if previous!=cid:raise ValueError(f'Reconstructed object {object_id} has inconsistent Experiment_Cell_ID assignments')
                mapped=object_tracks.get(object_id)
                if mapped!=cid:raise ValueError(f'Missing/conflicting object-track mapping for {object_id}')
        for event in md.get('lineage',[]):
            parent=event['parent']; daughters=event['daughters']; t=event['t']; fs=[f for f in md['frames'] if key(f)==key(event) and f['status']=='reviewed']
            if len(daughters)!=2 or len(set([parent,*daughters]))!=3:raise ValueError('Invalid lineage')
            present=lambda c,cond:any(cond(f['t']) and c in f.get('cells',{}).values() for f in fs)
            if not present(parent,lambda x:x<t) or present(parent,lambda x:x>=t) or any(not present(d,lambda x:x>=t) or present(d,lambda x:x<t) for d in daughters):raise ValueError('Lineage conflicts with reviewed identities')
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);p.add_argument('--nt',type=int);p.add_argument('--nz',type=int);p.add_argument('--xy-um',type=float);p.add_argument('--z-um',type=float);p.add_argument('--z-gate',type=float,default=12);p.add_argument('--t-gate',type=float,default=20);p.add_argument('--z-gap',type=int,default=1);p.add_argument('--t-gap',type=int,default=1);p.add_argument('--time-interval',type=float);p.add_argument('--plane-interval',type=float);p.add_argument('--max-speed-um-min',type=float,help='Optional motion gate based on nominal acquisition interval');p.add_argument('--no-registration',action='store_true');a=p.parse_args()
    if (a.folder/'experiment_cell_ids.json').exists():p.error('Accepted manifest exists; archive it explicitly before proposing again')
    md=propose(a.folder,a.nt,a.nz,a.xy_um,a.z_um,a.z_gate,a.t_gate,a.z_gap,a.t_gap,not a.no_registration,a.time_interval,a.plane_interval,a.max_speed_um_min);out=a.folder/'experiment_cell_ids.draft.json';save(out,md);print(out)
if __name__=='__main__':main()
