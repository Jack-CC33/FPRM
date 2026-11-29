"""Simplified napari workflow: reconstruct 3D cells, then link them across time."""
from __future__ import annotations
import argparse, copy, getpass, json, os
from pathlib import Path
import numpy as np
import tifffile
from experiment_cell_tracking import key, labels, label_path, validate, save, now


def _object_code_map(md):
    objects = sorted({v for f in md['frames'] for v in f.get('reconstruction_ids', {}).values() if v})
    return {v: i + 1 for i, v in enumerate(objects)}


class Review:
    def __init__(self, folder, md):
        self.folder = Path(folder)
        self.md = md
        self.history = []

    def initialize_manual(self):
        if self.md.get('manual_reconstruction'):
            return
        self.md['object_tracks'] = {}
        for f in self.md['frames']:
            if f['status'] in ('missing', 'excluded'):
                continue
            f.setdefault('proposed_cells', copy.deepcopy(f.get('cells', {})))
            f['reconstruction_ids'] = {}
            f['cells'] = dict.fromkeys(f.get('cells', {}))
            f.update(status='unreviewed', reconstruction_reviewed=False, tracking_reviewed=False)
        self.md['manual_reconstruction'] = True
        self.md['status'] = 'draft'

    def invalidate_tracking_fov(self, dataset_key):
        for f in self.md['frames']:
            if key(f) == dataset_key and f['status'] not in ('missing', 'excluded'):
                f.update(status='unreviewed', tracking_reviewed=False)

    def invalidate_reconstruction(self, dataset_key, t):
        self.invalidate_tracking_fov(dataset_key)
        for f in self.md['frames']:
            if key(f) == dataset_key and f['t'] == t and f['status'] not in ('missing', 'excluded'):
                for rid in f.get('reconstruction_ids', {}).values():
                    self.md.get('object_tracks', {}).pop(rid, None)
                f['cells'] = dict.fromkeys(f.get('cells', {}))
                f.update(status='unreviewed', reconstruction_reviewed=False, tracking_reviewed=False)

    def suggested_track(self, dataset_key, object_id):
        from collections import Counter
        votes = Counter(f.get('proposed_cells', {}).get(lab)
                        for f in self.md['frames'] if key(f) == dataset_key
                        for lab, rid in f.get('reconstruction_ids', {}).items() if rid == object_id)
        votes.pop(None, None)
        return votes.most_common(1)[0][0] if votes else None

    def change(self, fn):
        before = copy.deepcopy(self.md)
        try:
            fn()
        except Exception:
            self.md = before
            raise
        self.history.append(before)
        self.md['status'] = 'draft'

    def undo(self):
        if self.history:
            self.md = self.history.pop()
            return True
        return False

    def frame(self, dataset_key, t, z):
        return next(f for f in self.md['frames'] if key(f) == dataset_key and (f['t'], f['z']) == (t, z))

    def new_object_id(self, dataset_key, t):
        used = {v for f in self.md['frames'] if key(f) == dataset_key and f['t'] == t
                for v in f.get('reconstruction_ids', {}).values()}
        n = 1
        while f"{dataset_key[0]}_roi{dataset_key[1]}_T{t:03d}_R{n:04d}" in used:
            n += 1
        return f"{dataset_key[0]}_roi{dataset_key[1]}_T{t:03d}_R{n:04d}"

    def new_track_id(self):
        used = set(self.md.get('object_tracks', {}).values())
        used.update(v for f in self.md['frames'] for field in ('cells', 'proposed_cells') for v in f.get(field, {}).values() if v)
        n = 1
        while f"C{n:05d}" in used:
            n += 1
        return f"C{n:05d}"

    def add_label_to_object(self, dataset_key, t, z, label, object_id):
        f = self.frame(dataset_key, t, z)
        label = str(int(label))
        if label not in f.get('cells', {}):
            raise ValueError('Selected label is not present in this frame')
        if not object_id:
            raise ValueError('Create or select a reconstructed 3D cell first')
        def apply():
            self.invalidate_reconstruction(dataset_key, t)
            f.setdefault('reconstruction_ids', {})[label] = object_id
            f.setdefault('territory_ids', {}).setdefault(label, None)
            f['status'] = 'unreviewed'
        self.change(apply)

    def group_territory(self, dataset_key, t, territory_id, object_id):
        if not object_id:
            raise ValueError('No active 3D cell. Start a new 3D cell or use a selected 3D cell first.')
        if territory_id is None:
            raise ValueError('Selected label has no projection-territory suggestion')
        targets = []
        for f in self.md['frames']:
            if key(f) == dataset_key and f['t'] == t and f.get('territory_ids'):
                for label, tid in f['territory_ids'].items():
                    if tid == territory_id and f['status'] not in ('missing', 'excluded') and not f.get('reconstruction_ids', {}).get(label):
                        targets.append((f, label))
        if not targets:
            raise ValueError('No unassigned local labels overlap the selected territory')
        def apply():
            self.invalidate_reconstruction(dataset_key, t)
            for f, label in targets:
                f.setdefault('reconstruction_ids', {})[label] = object_id
                f['status'] = 'unreviewed'
        self.change(apply)
        return len(targets)

    def assign_object_to_track(self, dataset_key, object_id, cell_id):
        if not object_id or not cell_id:
            raise ValueError('Select a reconstructed object and an experiment cell ID')
        targets = []
        for f in self.md['frames']:
            if key(f) != dataset_key or f['status'] in ('missing', 'excluded'):
                continue
            for label, rid in f.get('reconstruction_ids', {}).items():
                if rid == object_id:
                    targets.append((f, label))
        if not targets:
            raise ValueError(f'No local labels belong to reconstructed object {object_id}')
        if any(not f.get('reconstruction_reviewed') for f, _ in targets):
            raise ValueError('Accept reconstruction for this timepoint before assigning a track.')
        times = {f['t'] for f, _ in targets}
        for f in self.md['frames']:
            if key(f) == dataset_key and f['t'] in times and f['status'] not in ('missing', 'excluded'):
                for lab, rid in f.get('reconstruction_ids', {}).items():
                    if rid != object_id and f.get('cells', {}).get(lab) == cell_id:
                        raise ValueError('This experiment ID already belongs to another reconstructed cell at this timepoint.')
        def apply():
            self.invalidate_tracking_fov(dataset_key)
            self.md.setdefault('object_tracks', {})[object_id] = cell_id
            for f, label in targets:
                f.setdefault('cells', {})[label] = cell_id
                f['status'] = 'unreviewed'
        self.change(apply)
        return len(targets)

    def mark_reconstruction_timepoint(self, dataset_key, t):
        """Accept Stage 1 reconstruction without requiring temporal track IDs."""
        frames = [f for f in self.md['frames'] if key(f) == dataset_key and f['t'] == t]
        problems = []
        for f in frames:
            if f['status'] in ('missing', 'excluded'):
                continue
            local_labels = set(f.get('cells', {}))
            reconstruction = f.get('reconstruction_ids', {})
            extra = sorted(set(reconstruction) - local_labels, key=int)
            if extra:
                problems.append(f"z{f['z']}: assignments for absent labels: {extra}")
        if problems:
            raise ValueError('Invalid reconstruction: ' + '; '.join(problems))
        def apply():
            for f in frames:
                if f['status'] not in ('missing', 'excluded'):
                    for lab in f['cells']:
                        if not f.get('reconstruction_ids', {}).get(lab):
                            f.setdefault('reconstruction_ids', {})[lab] = None
                            f['cells'][lab] = None
                    f.update(reconstruction_reviewed=True, reconstruction_reviewed_at=now())
        self.change(apply)
        return sum(1 for f in frames if f['status'] not in ('missing', 'excluded'))

    def mark_tracking_timepoint(self, dataset_key, t):
        """Accept Stage 2 with consistent IDs or wholly untracked objects."""
        frames = [f for f in self.md['frames'] if key(f) == dataset_key and f['t'] == t]
        problems = []
        object_labels = {}
        for f in frames:
            if f['status'] in ('missing', 'excluded'):
                continue
            if not f.get('reconstruction_reviewed'):
                problems.append(f"z{f['z']} ({f['basename']}): reconstruction has not been accepted")
                continue
            for label, object_id in f.get('reconstruction_ids', {}).items():
                if not object_id:
                    continue
                object_labels.setdefault(object_id, []).append((f['z'], label, f.get('cells', {}).get(label)))
        for object_id, members in sorted(object_labels.items()):
            assigned = {cid for _, _, cid in members if cid}
            mapped = self.md.get('object_tracks', {}).get(object_id)
            if mapped is None and all(cid is None for _, _, cid in members):
                continue
            member_assignments_complete = all(cid == mapped and bool(cid) for _, _, cid in members)
            if len(assigned) != 1 or mapped is None or assigned != {mapped} or not member_assignments_complete:
                locations = ', '.join(f'z{z}/label {lab}' for z, lab, _ in members)
                current = ', '.join(sorted(assigned)) if assigned else 'none'
                missing = [f'z{z}/label {lab}' for z, lab, cid in members if not cid]
                missing_text = ('; missing assignments: ' + ', '.join(missing)) if missing else ''
                problems.append(
                    f"3D cell {object_id} (labels {locations}) has no single consistent Experiment_Cell_ID; "
                    f"found {current}, object-track mapping is {mapped or 'missing'}{missing_text}. "
                    "In Stage 2, select one of its labels, choose the proposed track or start a new ID, "
                    "then add the reconstructed 3D cell to that track."
                )
        if problems:
            raise ValueError(
                f"Cannot accept tracking for t{t}. The following reconstruction or track assignments "
                "need attention:\n\n" + '\n'.join(problems)
            )
        def apply():
            for f in frames:
                if f['status'] not in ('missing', 'excluded'):
                    f.update(status='reviewed', tracking_reviewed=True, reviewed_at=now())
        self.change(apply)
        return sum(1 for f in frames if f['status'] not in ('missing', 'excluded'))

    def mark_tracking_fov(self, dataset_key):
        # Validate every timepoint on a temporary copy before committing anything.
        trial = Review(self.folder, copy.deepcopy(self.md))
        times = sorted({f['t'] for f in trial.md['frames'] if key(f) == dataset_key})
        if not times:
            raise ValueError('No timepoints in this FOV')
        count = 0
        for t in times:
            count += trial.mark_tracking_timepoint(dataset_key, t)
        self.change(lambda: self.md.update(trial.md))
        return count

    def accept(self, reviewer):
        md = copy.deepcopy(self.md)
        md.update(status='accepted', reviewer=reviewer, reviewed_at=now(), schema_version='2.0')
        validate(self.folder, md, True)
        out = self.folder / 'experiment_cell_ids.json'
        save(out, md)
        return out


def launch(folder, draft):
    # QT_API is also pinned in tracking-review.yaml; set it before importing napari/qtpy.
    os.environ.setdefault('QT_API', 'pyqt6')
    import napari
    from qtpy.QtWidgets import (QWidget, QVBoxLayout, QGridLayout, QPushButton,
        QLabel, QComboBox, QInputDialog, QMessageBox, QLineEdit, QGroupBox)
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

    folder = Path(folder)
    r = Review(folder, json.loads(Path(draft).read_text(encoding='utf-8-sig')))
    if not r.md.get('manual_reconstruction'):
        # Preserve the old draft; use a separate manual draft on first launch.
        manual = folder / 'experiment_cell_ids.manual.draft.json'
        if manual.exists():
            r = Review(folder, json.loads(manual.read_text(encoding='utf-8-sig')))
        else:
            r.initialize_manual()
            save(manual, r.md)
        draft = manual
    # Napari appearance preference; tolerate versions without this setting.
    try:
        from napari.settings import get_settings
        get_settings().appearance.font_size = 12
    except (AttributeError, ValueError, TypeError) as exc:
        print(f'Could not set napari font size: {exc}')
    viewer = napari.Viewer(title='FPRM cell reconstruction and tracking')
    # Napari creates QApplication; only construct QWidget after Viewer exists.
    panel = QWidget()
    layout = QVBoxLayout(panel)
    datasets = [key(s) for s in r.md['datasets']]
    dataset_select = QComboBox()
    dataset_select.addItems([f'{d} / ROI {roi}' for d, roi in datasets])
    layout.addWidget(dataset_select)
    mode = QComboBox(); mode.addItems(['1. Reconstruct 3D cells within T', '2. Link reconstructed cells across T'])
    layout.addWidget(mode)
    info = QLabel('Click a local Cellpose label in the main viewer.')
    info.setWordWrap(True); layout.addWidget(info)
    active_label = QLabel('No label selected'); layout.addWidget(active_label)
    active_id = QLabel('No active cell'); active_id.setWordWrap(True); layout.addWidget(active_id)
    legend = QLabel(
        '<span style="color:#ffb000">● Unassigned</span> &nbsp; '
        '<span style="color:#00e676">● Active 3D cell</span><br>'
        '<span style="color:#448aff">● Other 3D cell</span> &nbsp; '
        '<span style="color:#ff4fd8">● Active track</span><br>'
        '<span style="color:#a78bfa">● Other track</span> &nbsp; '
        '<span style="color:#ffffff">● Selected label</span>'
    )
    legend.setWordWrap(True); layout.addWidget(legend)
    fig = Figure(figsize=(4.8, 2.7)); canvas = FigureCanvasQTAgg(fig)
    canvas.setMinimumHeight(220); layout.addWidget(canvas)

    state = {'dataset_key': datasets[0], 'raw': None, 'local': None, 'territories': {},
             'selected_label': None, 'selected_tz': None, 'selected_object': None,
             'active_object': None, 'active_t': None, 'active_track': None, 'busy': False, 'code_map': {}}
    def current_tz():
        step = viewer.dims.current_step
        return int(step[0]), int(step[1])
    def current_frame():
        t, z = current_tz()
        return r.frame(state['dataset_key'], t, z)
    def warn(fn):
        def call(*args):
            try:
                result = fn(*args)
                refresh()
                return result
            except Exception as exc:
                QMessageBox.warning(panel, 'FPRM tracking review', str(exc))
                return None
        return call
    def add_button(text, fn, grid, row, col):
        b = QPushButton(text)
        callback = warn(fn)
        b.clicked.connect(lambda checked=False, callback=callback: callback())
        grid.addWidget(b, row, col)
        return b

    def load_dataset():
        state['busy'] = True
        state['dataset_key'] = datasets[dataset_select.currentIndex()]
        spec = next(s for s in r.md['datasets'] if key(s) == state['dataset_key'])
        frames = [f for f in r.md['frames'] if key(f) == state['dataset_key']]
        available = [f for f in frames if 'image_file' in f]
        if not available:
            raise ValueError('No I images available for this FOV')
        first = tifffile.imread(folder / available[0]['image_file'])
        if first.ndim != 2:
            raise ValueError('Expected 2D I images')
        shape = (len(spec['timepoints']), len(spec['z_positions']), *first.shape)
        raw = np.zeros(shape, dtype=first.dtype)
        local = np.zeros(shape, dtype=np.uint32)
        for f in available:
            t, z = f['t'], f['z']
            raw[t, z] = tifffile.imread(folder / f['image_file'])
            lp = label_path(folder, f['basename'])
            if lp.is_file():
                local[t, z] = labels(lp)
        territories = {}
        for t in spec['timepoints']:
            roi_suffix = '' if state['dataset_key'][1] is None else f'_roi{state["dataset_key"][1]}'
            tp = folder / f'FPRM_TrackingTerritories_{state["dataset_key"][0]}_t{t}{roi_suffix}.tif'
            if tp.is_file():
                territories[t] = labels(tp)
        state.update(raw=raw, local=local, territories=territories, selected_label=None,
                     selected_tz=None, selected_object=None, active_object=None, active_t=None,
                     active_track=None, code_map={})
        viewer.layers.clear()
        viewer.add_image(raw, name='I (raw)', contrast_limits=(0, max(1, float(np.percentile(raw, 99.5)))))
        local_layer = viewer.add_labels(local, name='Local Cellpose labels', opacity=0.38)
        local_layer.editable = False
        local_layer.mouse_drag_callbacks.append(click)
        rec_layer = viewer.add_labels(np.zeros(shape, np.uint32), name='Reconstructed 3D cells', opacity=0.45)
        rec_layer.editable = False
        track_layer = viewer.add_labels(np.zeros(shape, np.uint32), name='Experiment cell IDs', opacity=0.55)
        track_layer.editable = False
        from napari.utils.colormaps import DirectLabelColormap
        status_layer = viewer.add_labels(
            np.zeros(shape, np.uint8), name='Assignment status (outline)',
            colormap=DirectLabelColormap(color_dict={0: (0,0,0,0), None: (0,0,0,0), 1: '#ffb000', 2: '#00e676', 3: '#448aff', 4: '#ff4fd8', 5: '#a78bfa', 6: '#ffffff'}),
            opacity=1.0
        )
        status_layer.contour = 2
        status_layer.editable = False
        viewer.dims.axis_labels = ('T', 'Z', 'Y', 'X')
        state['busy'] = False
        refresh()
        viewer.layers.selection.active = viewer.layers["Local Cellpose labels"]

    def draw_projection():
        if state['raw'] is None:
            return
        t, z = current_tz()
        projection = np.max(state['raw'][t], axis=0)
        fig.clear(); ax = fig.add_subplot(111)
        ax.imshow(projection, cmap='gray', vmin=0, vmax=max(1, np.percentile(projection, 99.5)))
        territory = state['territories'].get(t)
        if territory is not None and np.max(territory) > 0:
            ax.contour(territory, levels=np.unique(territory)[1:], colors='yellow', linewidths=.7)
        fset = [f for f in r.md['frames'] if key(f) == state['dataset_key'] and f['t'] == t]
        for f in fset:
            if 'cells' not in f:
                continue
            a = state['local'][t, f['z']]
            for lab, rid in f.get('reconstruction_ids', {}).items():
                if rid and a.size and np.any(a == int(lab)):
                    yy, xx = np.argwhere(a == int(lab)).mean(0)
                    ax.text(xx, yy, rid.split('_')[-1], color='white', fontsize=6, ha='center')
        ax.set_title(f'Maximum-intensity Z projection | t{t}'); ax.axis('off')
        fig.tight_layout(); canvas.draw_idle()

    def refresh(*args):
        if state['busy'] or state['local'] is None:
            return
        t_now, z_now = current_tz()
        if state['active_t'] != t_now:
            state['active_object'] = None
        rec_codes = _object_code_map(r.md)
        track_names = sorted(set(v for f in r.md['frames'] for v in f.get('cells', {}).values() if v))
        track_codes = {v: i + 1 for i, v in enumerate(track_names)}
        rec_arr = np.zeros(state['local'].shape, np.uint32)
        track_arr = np.zeros(state['local'].shape, np.uint32)
        status_arr = np.zeros(state['local'].shape, np.uint8)
        current_mode = mode.currentIndex()
        for f in r.md['frames']:
            if key(f) != state['dataset_key'] or f['status'] in ('missing', 'excluded'):
                continue
            t, z = f['t'], f['z']; loc = state['local'][t, z]
            for lab, rid in f.get('reconstruction_ids', {}).items():
                rec_arr[t, z][loc == int(lab)] = rec_codes.get(rid, 0)
            for lab, cid in f.get('cells', {}).items():
                if cid:
                    track_arr[t, z][loc == int(lab)] = track_codes.get(cid, 0)
            rec_map = f.get('reconstruction_ids', {})
            track_map = r.md.get('object_tracks', {})
            for lab in f.get('cells', {}):
                mask = loc == int(lab)
                rid = rec_map.get(lab)
                cid = track_map.get(rid) if rid else None
                if current_mode == 1 and not cid and f.get("tracking_reviewed"):
                    continue
                if not rid and (current_mode == 1 or f.get('reconstruction_reviewed')):
                    continue
                if not rid:
                    code = 1  # no reconstructed 3D-cell assignment
                elif current_mode == 0:
                    code = 2 if rid == state['active_object'] else 3
                else:
                    code = 4 if cid and cid == state['active_track'] else (5 if cid else 1)
                if (state['selected_tz'] == (t, z) and state['selected_label'] == int(lab)):
                    code = 6
                status_arr[t, z][mask] = code
        viewer.layers['Reconstructed 3D cells'].data = rec_arr
        viewer.layers['Experiment cell IDs'].data = track_arr
        viewer.layers['Assignment status (outline)'].data = status_arr
        f = current_frame(); t, z = current_tz()
        lab = state['selected_label'] if state['selected_tz'] == (t, z) else None
        rid = f.get('reconstruction_ids', {}).get(str(lab)) if lab is not None else None
        state['selected_object'] = rid
        suggested = (f.get('cells', {}).get(str(lab)) or r.suggested_track(state['dataset_key'], rid)) if rid else None
        assigned_labels = [
            (ff['z'], ll) for ff in r.md['frames']
            if key(ff) == state['dataset_key'] and ff['t'] == t
            for ll, rr in ff.get('reconstruction_ids', {}).items() if rr == rid
        ] if rid else []
        if lab is None:
            selection_text = f'Selected label: none | click inside a colored Cellpose region'
        else:
            territory_id = f.get('territory_ids', {}).get(str(lab))
            reconstruction_text = f'Assigned to 3D cell {rid}' if rid else ('EXCLUDED from tracking' if f.get('reconstruction_reviewed') else 'UNASSIGNED to a 3D cell')
            confirmed = f.get('cells', {}).get(str(lab))
            if confirmed:
                track_text = f'Assigned Experiment ID: {confirmed}'
            elif rid and f.get('tracking_reviewed'):
                track_text = 'Excluded from tracked analysis'
            else:
                track_text = f'Proposed Experiment ID: {suggested} (not assigned)' if suggested else 'Experiment ID: not assigned' 
            if rid and state['active_object'] == rid:
                relation = ' (belongs to the active 3D cell)'
            elif rid:
                relation = ' (belongs to another reconstructed 3D cell)'
            else:
                relation = ''
            selection_text = (
                f'Selected: t{t}, z{z}, Cellpose label {lab}\n'
                f'3D assignment: {reconstruction_text}{relation}\n'
                f'Experiment tracking: {track_text}\n'
                f'Projection territory: {territory_id if territory_id is not None else "none"}'
            )
        active_label.setText(selection_text)
        active_id.setText(
            f'Active 3D cell: {state["active_object"] or "none"} | '
            f'Active experiment ID: {state["active_track"] or "none"}'
        )
        local_count = len(f.get('cells', {}))
        rec_map = f.get('reconstruction_ids', {})
        assigned_count = sum(1 for lab0 in f.get('cells', {}) if rec_map.get(lab0))
        unassigned_labels = [lab0 for lab0 in f.get('cells', {}) if not rec_map.get(lab0)]
        object_count = len({v for v in rec_map.values() if v})
        untracked_objects = sorted(obj for obj in set(rec_map.values()) if obj and obj not in r.md.get('object_tracks', {}))
        info.setText(
            f'{f["basename"]} | Frame status: {f["status"]} | '
            f'Reconstruction: {"accepted" if f.get("reconstruction_reviewed") else "not accepted"}\n'
            f'{local_count} local labels | {assigned_count} assigned | '
            f'{len(unassigned_labels)} unassigned | {object_count} reconstructed 3D cells | '
            f'{len(untracked_objects)} without Experiment ID'
        )
        draw_projection()
        update_progress()

    def click(layer, event):
        if event.type != 'mouse_press' or layer.name != 'Local Cellpose labels':
            return
        try:
            data_pos = layer.world_to_data(event.position)
            idx = np.rint(data_pos).astype(int)
            if len(idx) != 4 or np.any(idx < 0) or np.any(idx >= np.array(state['local'].shape)):
                return
            t, z, y, x = map(int, idx)
            lab = int(state['local'][t, z, y, x])
            if mode.currentIndex() == 1 and not r.frame(state['dataset_key'], t, z).get('reconstruction_ids', {}).get(str(lab)):
                lab = 0
            state['selected_label'] = lab if lab > 0 else None
            state['selected_tz'] = (t, z)
            viewer.dims.set_current_step(0, t); viewer.dims.set_current_step(1, z)
            refresh()
        except Exception:
            return

    recon_group = QGroupBox('Stage 1 — Reconstruct a 3D cell within the current timepoint')
    recon_layout = QGridLayout(recon_group); layout.addWidget(recon_group)
    def start_object():
        t, _ = current_tz(); state['active_object'] = r.new_object_id(state['dataset_key'], t); state['active_t'] = t
    def use_selected_object():
        if state['selected_object'] is None:
            raise ValueError('Click a label with an existing reconstruction suggestion first')
        state['active_object'] = state['selected_object']; state['active_t'] = current_tz()[0]
    def add_selected_label():
        if not state['active_object'] or state['active_t'] != current_tz()[0]:
            raise ValueError('No active 3D cell. Select Start new 3D cell or Use selected 3D cell first.')
        if state['selected_tz'] != current_tz():
            raise ValueError('Click a label in the current plane first.')
        if state['selected_label'] is None: raise ValueError('Click a local label first')
        t, z = state['selected_tz']
        r.add_label_to_object(state['dataset_key'], t, z, state['selected_label'], state['active_object'])
    def group_territory():
        if not state['active_object'] or state['active_t'] != current_tz()[0]:
            raise ValueError('No active 3D cell. Select Start new 3D cell or Use selected 3D cell first.')
        if state['selected_tz'] != current_tz():
            raise ValueError('Click a label in the current plane first.')
        if state['selected_label'] is None: raise ValueError('Click a local label first')
        t, z = state['selected_tz']; f = r.frame(state['dataset_key'], t, z)
        tid = f.get('territory_ids', {}).get(str(state['selected_label']))
        count = r.group_territory(state['dataset_key'], t, tid, state['active_object'])
        QMessageBox.information(panel, 'Territory grouping', f'Added {count} local labels from this projection territory.')
    def finish_object(): state['active_object'] = None
    add_button('Start new 3D cell', start_object, recon_layout, 0, 0)
    add_button('Use selected 3D cell', use_selected_object, recon_layout, 0, 1)
    add_button('Add selected label (F)', add_selected_label, recon_layout, 1, 0)
    add_button('Group selected projection territory', group_territory, recon_layout, 1, 1)
    add_button('Finish 3D cell', finish_object, recon_layout, 2, 0)

    track_group = QGroupBox('Stage 2 — Link reconstructed cells across time')
    track_layout = QGridLayout(track_group); layout.addWidget(track_group)
    def start_track(): state['active_track'] = r.new_track_id()
    def use_suggestion():
        if state['selected_object'] is None: raise ValueError('Select a reconstructed 3D cell first')
        cid = r.md.get('object_tracks', {}).get(state['selected_object']) or r.suggested_track(state['dataset_key'], state['selected_object'])
        if not cid: raise ValueError('No automatic track suggestion for this object')
        state['active_track'] = cid
    def add_selected_object():
        if state['selected_object'] is None: raise ValueError('Select a reconstructed 3D cell first')
        if not state['active_track']: raise ValueError('Start a new track or use the suggested track first')
        count = r.assign_object_to_track(state['dataset_key'], state['selected_object'], state['active_track'])
        info.setText(f'Assigned {count} local labels to {state["active_track"]}.')
    def finish_track(): state['active_track'] = None
    add_button('Start new experiment cell ID', start_track, track_layout, 0, 0)
    add_button('Use proposed track ID', use_suggestion, track_layout, 0, 1)
    add_button('Add selected 3D cell to track (F)', add_selected_object, track_layout, 1, 0)
    add_button('Finish track', finish_track, track_layout, 1, 1)

    progress_group = QGroupBox('Review progress')
    progress_layout = QGridLayout(progress_group)
    layout.addWidget(progress_group)

    def update_progress():
        while progress_layout.count():
            item = progress_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        reconstruction = mode.currentIndex() == 0
        current = state['dataset_key']
        entries = []
        if reconstruction:
            spec = next(s for s in r.md['datasets'] if key(s) == current)
            for t in spec['timepoints']:
                entries.append((f't{t}', current, t))
        else:
            for i, dk in enumerate(datasets):
                entries.append((f'FOV {i+1}', dk, None))
        for i, (name, dk, t) in enumerate(entries):
            frames = [f for f in r.md['frames'] if key(f) == dk and (t is None or f['t'] == t) and f['status'] not in ('missing', 'excluded')]
            flag = 'reconstruction_reviewed' if reconstruction else 'tracking_reviewed'
            done = bool(frames) and all(f.get(flag) for f in frames)
            color = ('#448aff' if reconstruction else '#a78bfa') if done else '#ffb000'
            tile = QLabel(name + (' ✓' if done else ''))
            tile.setStyleSheet(f'background:{color};color:#111;padding:5px;border-radius:3px;')
            tile.setToolTip(f'{dk}: {name} — ' + ('accepted' if done else 'unfinished') if frames else f'{dk}: {name} — no available frames')
            if not frames:
                tile.setStyleSheet('background:#777;color:white;padding:5px;')
            progress_layout.addWidget(tile, i // 5, i % 5)

    def advance(delta):
        axis = 1 if mode.currentIndex() == 0 else 0
        step = viewer.dims.current_step[axis]
        limit = state['local'].shape[axis] - 1
        viewer.dims.set_current_step(axis, max(0, min(limit, step + delta)))

    review_group = QGroupBox('Review and save')
    review_layout = QGridLayout(review_group); layout.addWidget(review_group)
    def accept_t():
        t, _ = current_tz()
        if mode.currentIndex() == 0:
            omitted = sum(1 for f in r.md['frames'] if key(f) == state['dataset_key'] and f['t'] == t and f['status'] not in ('missing', 'excluded') for lab in f.get('cells', {}) if not f.get('reconstruction_ids', {}).get(lab))
            if omitted and QMessageBox.question(panel, 'Confirm omitted regions', f'{omitted} unassigned local regions across this timepoint will be excluded from Stage 2. Continue?') != QMessageBox.Yes:
                return
            count = r.mark_reconstruction_timepoint(state['dataset_key'], t)
            QMessageBox.information(
                panel, 'Reconstruction accepted',
                f'Accepted 3D reconstruction for {count} available Z frames at t{t}.\n\n'
                'Persistent Experiment_Cell_ID assignments are not required until Stage 2.'
            )
        else:
            omitted = {rid for f in r.md['frames']
                       if key(f) == state['dataset_key'] and f['status'] not in ('missing', 'excluded')
                       for rid in f.get('reconstruction_ids', {}).values()
                       if rid and not r.md.get('object_tracks', {}).get(rid)}
            if omitted and QMessageBox.question(panel, 'Confirm untracked cells',
                    f'{len(omitted)} reconstructed 3D cells have no track and will be excluded from tracked analysis. Continue?') != QMessageBox.Yes:
                return
            count = r.mark_tracking_fov(state['dataset_key'])
            QMessageBox.information(
                panel, 'Tracking accepted',
                f'Accepted persistent cell-ID assignments for {count} available frames in this FOV/ROI.'
            )
    def exclude_current_frame():
        t, z = current_tz(); f = r.frame(state['dataset_key'], t, z)
        reason, ok = QInputDialog.getText(panel, 'Exclude frame', 'Reason (e.g. imaging failure):')
        if not ok or not reason.strip(): return
        def apply():
            r.invalidate_tracking_fov(state['dataset_key'])
            f.update(status='excluded', reason=reason.strip(), reviewed_at=now())
        r.change(apply)
    def save_draft(): save(draft, r.md, replace=True)
    def finalize():
        if QMessageBox.question(panel, 'Finalize identity manifest', 'Validate and accept all reviewed FOVs?') != QMessageBox.Yes:
            return
        reviewer, ok = QInputDialog.getText(panel, 'Reviewer', 'Reviewer name:', text=getpass.getuser())
        if not ok: return
        out = r.accept(reviewer.strip() or getpass.getuser())
        QMessageBox.information(panel, 'Accepted', f'Saved {out}')
    accept_button = add_button('Accept reconstruction (current T)', accept_t, review_layout, 0, 0)
    add_button('Exclude current frame', exclude_current_frame, review_layout, 0, 1)
    add_button('Undo last edit', r.undo, review_layout, 1, 0)
    add_button('Save draft', save_draft, review_layout, 1, 1)
    add_button('Finalize all FOVs', finalize, review_layout, 2, 0)

    back_button = add_button('Previous (E)', lambda: advance(-1), review_layout, 3, 0)
    next_button = add_button('Advance (Space)', lambda: advance(1), review_layout, 3, 1)
    back_button.setToolTip('E: previous Z in Stage 1 or previous T in Stage 2')
    next_button.setToolTip('Space: next Z in Stage 1 or next T in Stage 2')

    @viewer.bind_key('F', overwrite=True)
    def shortcut_add(_viewer):
        warn(add_selected_label if mode.currentIndex() == 0 else add_selected_object)()

    @viewer.bind_key('Space', overwrite=True)
    def shortcut_next(_viewer):
        warn(lambda: advance(1))()

    @viewer.bind_key('E', overwrite=True)
    def shortcut_back(_viewer):
        warn(lambda: advance(-1))()

    def mode_changed(*args):
        reconstruction_mode = mode.currentIndex() == 0
        recon_group.setVisible(reconstruction_mode)
        track_group.setVisible(not reconstruction_mode)
        accept_button.setText(
            'Accept reconstruction (current T)' if reconstruction_mode
            else 'Accept tracking (current FOV/ROI)'
        )
        back_button.setText("Previous Z (E)" if reconstruction_mode else "Previous T (E)")
        next_button.setText("Advance Z (Space)" if reconstruction_mode else "Advance T (Space)")
        refresh()
        if "Local Cellpose labels" in viewer.layers:
            viewer.layers.selection.active = viewer.layers["Local Cellpose labels"]
    mode.currentIndexChanged.connect(mode_changed)
    dataset_select.currentIndexChanged.connect(lambda *_: load_dataset())
    viewer.dims.events.current_step.connect(refresh)
    viewer.window.add_dock_widget(panel, area='right', name='Simple cell reconstruction and tracking')
    mode_changed(); load_dataset(); napari.run()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--draft', type=Path)
    args = parser.parse_args()
    draft = args.draft or args.folder / 'experiment_cell_ids.draft.json'
    launch(args.folder, draft)


if __name__ == '__main__':
    main()
