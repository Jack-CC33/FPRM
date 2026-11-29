import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import tifffile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Segmentation'))
from experiment_cell_tracking import propose, validate
from prepare_tracking_projections import prepare
from review_experiment_cell_ids import Review
from metadata_distribution_and_cleanup import distribute


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ReconstructionTests(unittest.TestCase):
    def test_projection_generation_and_territory_seeding(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for z in range(2):
                image = np.zeros((32, 32), np.uint16)
                image[8:18, 5:12] = 100 + z
                lab = np.zeros((32, 32), np.uint16)
                lab[8:18, 5:12] = z + 1
                tifffile.imwrite(folder / f'I_sample_t0_z{z}.tif', image)
                tifffile.imwrite(folder / f'FPRM_Step2_CellLabels_sample_t0_z{z}.tif', lab)
            outs = prepare(folder)
            self.assertEqual(len(outs), 1)
            projection = tifffile.imread(folder / 'FPRM_TrackingProjection_sample_t0.tif')
            self.assertEqual(int(projection.max()), 101)
            territory = np.zeros((32, 32), np.uint16)
            territory[6:20, 3:15] = 1
            tifffile.imwrite(folder / 'FPRM_TrackingTerritories_sample_t0.tif', territory)
            md = propose(folder, 1, 2, 1.0, 1.0, 8, 8, register=False)
            frames = md['frames']
            self.assertEqual(frames[0]['reconstruction_ids']['1'], frames[1]['reconstruction_ids']['2'])
            self.assertEqual(frames[0]['territory_ids']['1'], 1)
            self.assertIn(frames[0]['reconstruction_ids']['1'], md['object_tracks'])

    def test_multiple_local_labels_share_one_experiment_id_and_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            frames = []
            object_id = 'sample_roiNone_T000_R0001'
            for z in range(2):
                lab = np.zeros((20, 20), np.uint16)
                if z == 0:
                    lab[4:10, 2:8] = 1
                    lab[4:10, 12:18] = 2
                    local_labels = (1, 2)
                else:
                    lab[7:13, 7:13] = 3
                    local_labels = (3,)
                image_name = f'I_sample_t0_z{z}.tif'
                label_name = f'FPRM_Step2_CellLabels_sample_t0_z{z}.tif'
                tifffile.imwrite(folder / image_name, np.ones_like(lab))
                tifffile.imwrite(folder / label_name, lab)
                tifffile.imwrite(folder / f'P_sample_t0_z{z}.tif', np.ones_like(lab, dtype=np.uint16))
                tifffile.imwrite(folder / f'S_sample_t0_z{z}.tif', np.ones_like(lab, dtype=np.uint16))
                mito = np.zeros_like(lab, np.uint8)
                for label in local_labels:
                    yy, xx = np.nonzero(lab == label)
                    mito[yy[:len(yy)//2], xx[:len(xx)//2]] = 255
                cell = lab > 0
                cyto = (cell & (mito == 0)).astype(np.uint8) * 255
                tifffile.imwrite(folder / f'FPRM_Step3_CellMask_sample_t0_z{z}.tif', cell.astype(np.uint8) * 255)
                tifffile.imwrite(folder / f'FPRM_Step3_MitoMask_sample_t0_z{z}.tif', mito)
                tifffile.imwrite(folder / f'FPRM_Step3_CytoMask_sample_t0_z{z}.tif', cyto)
                frames.append({
                    'dataset': 'sample', 'roi': None, 't': 0, 'z': z,
                    'basename': f'sample_t0_z{z}', 'status': 'unreviewed',
                    'image_file': image_name, 'cell_labels_sha256': digest(folder / label_name),
                    'cells': {str(label): 'C00001' for label in local_labels},
                    'reconstruction_ids': {str(label): object_id for label in local_labels},
                    'territory_ids': {str(label): 1 for label in local_labels},
                })
            (folder / 'metadata.json').write_text(json.dumps({'SPvit': 0.455, 'SPfree': 0.909}))
            md = {
                'schema_version': '2.0', 'status': 'draft',
                'datasets': [{'dataset': 'sample', 'roi': None, 'timepoints': [0], 'z_positions': [0, 1]}],
                'frames': frames, 'lineage': [], 'events': [],
                'object_tracks': {object_id: 'C00001'},
            }
            review = Review(folder, md)
            review.mark_reconstruction_timepoint(('sample', None), 0)
            review.mark_tracking_timepoint(('sample', None), 0)
            accepted_path = review.accept('test reviewer')
            accepted = json.loads(accepted_path.read_text())
            self.assertEqual(accepted['frames'][0]['cells']['1'], accepted['frames'][0]['cells']['2'])
            self.assertTrue(validate(folder, accepted, True))
            published = distribute(folder)
            self.assertTrue((published / 'experiment_cell_ids.json').is_file())
            with tifffile.TiffFile(published / 'FPRM_Step2_CellLabels_sample_t0_z0.tif') as tif:
                record = json.loads(tif.pages[0].tags[65000].value)['FPRM']
                self.assertEqual(record['experiment_cell_identity']['frame']['cells']['1'], 'C00001')
                self.assertEqual(record['experiment_cell_identity']['frame']['cells']['2'], 'C00001')



    def test_reconstruction_acceptance_does_not_require_experiment_track(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            lab = np.zeros((12, 12), np.uint16)
            lab[2:5, 2:5] = 1
            lab[7:10, 7:10] = 2
            image_name = 'I_sample_t0_z0.tif'
            label_name = 'FPRM_Step2_CellLabels_sample_t0_z0.tif'
            tifffile.imwrite(folder / image_name, np.ones_like(lab))
            tifffile.imwrite(folder / label_name, lab)
            object_id = 'sample_roiNone_T000_R0001'
            frame = {
                'dataset': 'sample', 'roi': None, 't': 0, 'z': 0,
                'basename': 'sample_t0_z0', 'status': 'unreviewed',
                'image_file': image_name,
                'cell_labels_sha256': digest(folder / label_name),
                'cells': {'1': None, '2': None},
                'reconstruction_ids': {'1': object_id, '2': object_id},
                'territory_ids': {'1': 1, '2': 1},
            }
            md = {
                'schema_version': '2.0', 'status': 'draft',
                'datasets': [{'dataset': 'sample', 'roi': None, 'timepoints': [0], 'z_positions': [0]}],
                'frames': [frame], 'lineage': [], 'events': [], 'object_tracks': {},
            }
            review = Review(folder, md)
            self.assertEqual(review.mark_reconstruction_timepoint(('sample', None), 0), 1)
            self.assertTrue(frame['reconstruction_reviewed'])
            self.assertEqual(frame['status'], 'unreviewed')
            with self.assertRaisesRegex(ValueError, 'no single consistent Experiment_Cell_ID'):
                review.mark_tracking_timepoint(('sample', None), 0)
            review.assign_object_to_track(('sample', None), object_id, 'C00001')
            self.assertEqual(review.mark_tracking_timepoint(('sample', None), 0), 1)
            self.assertEqual(frame['status'], 'reviewed')

    def test_reconstruction_acceptance_reports_unassigned_local_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            frame = {
                'dataset': 'sample', 'roi': None, 't': 0, 'z': 0,
                'basename': 'sample_t0_z0', 'status': 'unreviewed',
                'cells': {'1': None, '2': None},
                'reconstruction_ids': {'1': 'object-1'},
            }
            review = Review(folder, {
                'frames': [frame], 'object_tracks': {},
            })
            with self.assertRaisesRegex(ValueError, 'labels without a 3D-cell assignment: 2'):
                review.mark_reconstruction_timepoint(('sample', None), 0)



if __name__ == '__main__':
    unittest.main()
