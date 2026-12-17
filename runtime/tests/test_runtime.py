import importlib.util
import io
import json
import shutil
from pathlib import Path

import ismrmrd
import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[2]
TEMPLATE = REPO / 'containers/julia-recon-template'


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


bridge = module('julia_runtime', REPO / 'runtime/bridge.py')
prepare = module('prepare_runtime', REPO / 'runtime/prepare.py').prepare

XML = '''<?xml version="1.0"?><ismrmrdHeader xmlns="http://www.ismrm.org/ISMRMRD">
<encoding><encodedSpace><matrixSize><x>8</x><y>1</y><z>1</z></matrixSize><fieldOfView_mm><x>256</x><y>256</y><z>8</z></fieldOfView_mm></encodedSpace>
<reconSpace><matrixSize><x>8</x><y>1</y><z>1</z></matrixSize><fieldOfView_mm><x>256</x><y>256</y><z>8</z></fieldOfView_mm></reconSpace>
<encodingLimits/><trajectory>cartesian</trajectory></encoding></ismrmrdHeader>'''


class Connection:
    metadata_xml = XML

    def __init__(self, messages=()):
        self.messages = messages
        self.images = []
        self.closed = False

    def __iter__(self):
        return iter(self.messages)

    def send_image(self, image):
        # Exercise the actual MRD wire serializer, including metadata and geometry.
        stream = io.BytesIO()
        image.serialize_into(stream.write)
        stream.seek(0)
        self.images.append(ismrmrd.Image.deserialize_from(stream.read))

    def send_logging(self, level, text):
        pass

    def send_close(self):
        self.closed = True


def messages():
    acquisitions = []
    for count, average in [(3, 2), (5, 3)]:
        acquisition = ismrmrd.Acquisition()
        acquisition.resize(count, 2)
        acquisition.data[:] = np.arange(2 * count).reshape(2, count) + 2j
        acquisition.idx.kspace_encode_step_1 = 7
        acquisition.idx.average = average
        acquisition.idx.user[0] = 23
        acquisition.set_flag(ismrmrd.ACQ_IS_PARALLEL_CALIBRATION)
        acquisition.position = (10., 20., 30.)
        acquisition.read_dir = (1., 0., 0.)
        acquisition.phase_dir = (0., 1., 0.)
        acquisition.slice_dir = (0., 0., 1.)
        acquisitions.append(acquisition)
    waveform = ismrmrd.Waveform()
    waveform.resize(4, 2)
    waveform.data[:] = np.arange(8, dtype=np.uint32).reshape(2, 4)
    waveform.waveform_id = 6
    image = ismrmrd.Image.from_array(np.arange(12, dtype=np.float32).reshape(3, 4), transpose=False)
    return [acquisitions[0], waveform, 'scanner text', image, acquisitions[1]]


def response(directory, records, **arrays):
    (directory / 'output.json').write_text(json.dumps(records))
    np.savez(directory / 'output.npz', **arrays)


def volume_record(**kwargs):
    return dict(data_key='volume', fov_mm=[40., 30., 20.], reference=1,
                position_mm=[10., 20., 30.], read_dir=[0., 1., 0.],
                phase_dir=[-1., 0., 0.], slice_dir=[0., 0., 1.], **kwargs)


def test_parameters_all_types_and_unknown_keys():
    label = json.loads((TEMPLATE / 'OpenReconLabel.json').read_text())
    values = bridge.parameters(label, {'parameters': dict(matrix='16', background='0.4',
                                secondimage='true', description='custom', extra={'future': 1})})
    assert values['matrix'] == 16 and type(values['matrix']) is int
    assert values['background'] == 0.4 and type(values['background']) is float
    assert values['secondimage'] is True and values['description'] == 'custom'
    assert values['config'] == 'juliarecon' and values['extra'] == {'future': 1}
    for key, value in [('matrix', 8.5), ('matrix', True), ('background', 'nan'),
                       ('secondimage', 'maybe'), ('config', 'wrong')]:
        with pytest.raises(ValueError):
            bridge.parameters(label, {'parameters': {key: value}})


def test_receive_preserves_stream_order_and_original_values(tmp_path):
    incoming = messages()
    headers = bridge.receive(Connection(incoming), tmp_path, {'unknown': None}, {})
    assert len(headers) == 2
    dataset = ismrmrd.Dataset(str(tmp_path / 'input.h5'), 'dataset', create_if_needed=False)
    try:
        assert dataset.number_of_acquisitions() == 2
        assert dataset.number_of_waveforms() == 1
        for index, original in enumerate((incoming[0], incoming[4])):
            copy = dataset.read_acquisition(index)
            assert bytes(copy.getHead()) == bytes(original.getHead())
            np.testing.assert_array_equal(copy.data, original.data)
            np.testing.assert_array_equal(copy.traj, original.traj)
    finally:
        dataset.close()
    request = json.loads((tmp_path / 'request.json').read_text())
    assert request['events'] == [dict(kind='acquisition', index=1), dict(kind='waveform', index=1),
                                  dict(kind='extra', index=1), dict(kind='extra', index=2),
                                  dict(kind='acquisition', index=2)]
    assert request['waveforms'][0]['header']['waveform_id'] == 6
    with np.load(tmp_path / 'supplementary.npz') as arrays:
        np.testing.assert_array_equal(arrays['waveform_1'], incoming[1].data.T)
        np.testing.assert_array_equal(arrays['image_2'], incoming[3].data)
    assert (tmp_path / 'metadata.xml').read_text() == XML


def test_two_2d_images_scaling_and_series(tmp_path):
    a, b = np.arange(12).reshape(3, 4), np.zeros((2, 7))
    response(tmp_path, [dict(data_key='a', fov_mm=[40., 30., 2.], reference=1),
                        dict(data_key='b', fov_mm=[70., 20., 4.], reference=1)], a=a, b=b)
    connection = Connection()
    assert bridge.send_results(connection, tmp_path, [messages()[0].getHead()]) == 2
    first, second = connection.images
    assert first.data.shape == (1, 1, 3, 4) and second.data.shape == (1, 1, 2, 7)
    assert first.image_series_index == 1 and second.image_series_index == 2
    assert first.data.max() == pytest.approx(4095) and second.data.max() == 0
    np.testing.assert_allclose(first.data[0, 0], a * (4095 / a.max()), atol=0.001)


@pytest.mark.parametrize('mode', ['volume', 'slices'])
def test_3d_axes_positions_and_common_volume_scaling(tmp_path, mode):
    volume = np.arange(24, dtype=np.float32).reshape(3, 4, 2)
    response(tmp_path, [volume_record(volume_mode=mode)], volume=volume)
    connection = Connection()
    count = bridge.send_results(connection, tmp_path, [messages()[0].getHead()])
    expected = volume.transpose(2, 0, 1) * (4095 / volume.max())
    if mode == 'volume':
        assert count == 1 and connection.images[0].data.shape == (1, 2, 3, 4)
        assert list(connection.images[0].getHead().matrix_size) == [4, 3, 2]
        np.testing.assert_allclose(connection.images[0].data[0], expected, atol=0.001)
        assert list(connection.images[0].position) == [10., 20., 30.]
    else:
        assert count == 2
        for k, image in enumerate(connection.images):
            assert list(image.getHead().matrix_size) == [4, 3, 1]
            assert list(image.position) == [10., 20., 25. + 10 * k]
            assert image.field_of_view[2] == 10.
            np.testing.assert_allclose(image.data[0, 0], expected[k], atol=0.001)
        # The first slice must not be independently normalized to 4095.
        assert connection.images[0].data.max() < 4095
    for image in connection.images:
        assert list(image.read_dir) == [0., 1., 0.]
        assert list(image.phase_dir) == [-1., 0., 0.]


def test_32_slice_volume_has_distinct_geometry_and_volume_metadata(tmp_path):
    volume = np.arange(3 * 4 * 32, dtype=np.float32).reshape(3, 4, 32)
    record = volume_record(volume_mode='slices')
    record.update(fov_mm=[40., 30., 64.], read_dir=[0., 1., 0.],
                  phase_dir=[0., 0., 1.], slice_dir=[1., 0., 0.])
    response(tmp_path, [record], volume=volume)
    connection = Connection()
    assert bridge.send_results(connection, tmp_path, [messages()[0].getHead()]) == 32
    series_uids = set()
    for k, image in enumerate(connection.images):
        np.testing.assert_allclose(image.position, [10. + (k - 15.5) * 2., 20., 30.])
        assert image.slice == k and image.image_index == k + 1
        assert image.field_of_view[2] == 2.
        meta = ismrmrd.Meta.deserialize(image.attribute_string)
        assert meta['VolumetricProperties'] == 'VOLUME'
        assert meta['VolumeBasedCalculationTechnique'] == 'NONE'
        assert meta['NumberOfSlices'] == '32'
        assert meta['slice_count'] == '32'
        assert meta['partition_count'] == '1'
        np.testing.assert_allclose(np.asarray(meta['SlicePosLightMarker'], dtype=float), image.position)
        series_uids.add(meta['SeriesInstanceUID'])
        np.testing.assert_allclose(image.data[0, 0],
                                   volume[:, :, k] * (4095 / volume.max()), atol=0.001)
    assert len(series_uids) == 1


def test_3d_requires_explicit_geometry(tmp_path):
    record = volume_record()
    record.pop('position_mm')
    response(tmp_path, [record], volume=np.zeros((3, 4, 2)))
    with pytest.raises(ValueError, match='explicit centre'):
        bridge.send_results(Connection(), tmp_path, [messages()[0].getHead()])


def test_failure_closes_connection(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, 'ROOT', TEMPLATE)
    def fail(*args):
        raise RuntimeError('synthetic failure')
    monkeypatch.setattr(bridge, 'run_julia', fail)
    connection = Connection(messages())
    with pytest.raises(RuntimeError, match='synthetic failure'):
        bridge.process(connection, {}, None)
    assert connection.closed


def test_prepare_resource_changes_and_new_parameter(tmp_path):
    repo = tmp_path / 'repo'
    shutil.copytree(REPO / 'runtime', repo / 'runtime', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(TEMPLATE, repo / 'containers/example', ignore=shutil.ignore_patterns('generated', 'src', '__pycache__'))
    schema = repo / 'vendor/openrecon/recipes/OpenReconSchema_1.1.0.json'
    schema.parent.mkdir(parents=True)
    shutil.copy2(REPO / 'vendor/openrecon/recipes/OpenReconSchema_1.1.0.json', schema)
    root = repo / 'containers/example'
    label = json.loads((root / 'OpenReconLabel.json').read_text())
    label['reconstruction'].update(min_count_required_cpu_cores=4, min_required_memory=2048)
    label['parameters'].append(dict(id='iterations', label={'en': 'Iterations'}, type='int', minimum=1, maximum=100, default=7))
    (root / 'OpenReconLabel.json').write_text(json.dumps(label))
    prepare(root)
    settings = json.loads((root / 'generated/runtime.json').read_text())
    assert settings == dict(julia_threads=1, bart_threads=4, memory_mb=2048, sysimage=True)
    assert bridge.parameters(label, {})['iterations'] == 7
    assert json.loads((root / 'generated/defaults.json').read_text())['iterations'] == 7
    before = (root / 'build.yaml').read_bytes()
    prepare(root)
    assert (root / 'build.yaml').read_bytes() == before


def test_image_identity_persists_across_frame_jobs(tmp_path):
    connection = Connection()
    counters, series_uids = {}, {}
    for frame in range(2):
        response(tmp_path, [dict(data_key='image', fov_mm=[40., 30., 2.], slice=frame)], image=np.ones((3, 4)))
        bridge.send_results(connection, tmp_path, [messages()[0].getHead()],
                            counters=counters, series_uids=series_uids)
    assert [image.image_index for image in connection.images] == [1, 2]
    assert [image.slice for image in connection.images] == [0, 1]
    metas = [ismrmrd.Meta.deserialize(image.attribute_string) for image in connection.images]
    assert metas[0]['SeriesInstanceUID'] == metas[1]['SeriesInstanceUID']
    assert metas[0]['SOPInstanceUID'] != metas[1]['SOPInstanceUID']
