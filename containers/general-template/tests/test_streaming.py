"""Check trigger timing without running Julia, Docker or a simulation."""
import importlib.util
import sys
from pathlib import Path

import ismrmrd
import pytest

ROOT = Path(__file__).resolve().parents[3]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.modules['julia_runtime'] = load('julia_runtime', ROOT / 'runtime/bridge.py')
stream = load('generaltemplate', Path(__file__).resolve().parents[1] / 'generaltemplate.py')


def acquisition(index, line, mode, last=False):
    item = ismrmrd.Acquisition()
    item.resize(128, 1)
    item.idx.kspace_encode_step_1 = line
    if mode == 'flag':
        item.idx.repetition = index
    else:
        item.idx.slice = index
    if last:
        item.set_flag(ismrmrd.ACQ_LAST_IN_SLICE)
    return item


@pytest.mark.parametrize('mode', ['flag', 'slice'])
def test_twenty_slices_emit_before_end_of_stream(mode):
    sent, events = [], []
    def incoming():
        for index in range(20):
            for line in range(128):
                yield acquisition(index, line, mode, last=(line == 127))
                if mode == 'slice' and index > 0 and line == 0:
                    assert sent == list(range(index))
            if mode == 'flag':
                assert sent == list(range(index + 1))
            else:
                assert sent == list(range(index))
        yield None
    def emit(frame, index):
        assert len(frame) == 128
        sent.append(index)
    stream.stream_frames(incoming(), mode, 128, 20, emit, events.append)
    assert sent == list(range(20))
    trigger = 'LAST_IN_SLICE' if mode == 'flag' else 'SLC_change'
    assert sum(f'trigger={trigger}' in event for event in events) == (20 if mode == 'flag' else 19)
    assert sum('trigger=end_of_stream' in event for event in events) == (0 if mode == 'flag' else 1)


@pytest.mark.parametrize('mode', ['flag', 'slice'])
def test_incomplete_slice_fails(mode):
    frame = [acquisition(0, line, mode, last=(line == 126)) for line in range(127)]
    if mode == 'slice':
        frame.append(acquisition(1, 0, mode))
    with pytest.raises(ValueError, match='Incomplete or repeated'):
        stream.stream_frames(frame, mode, 128, 20, lambda *args: pytest.fail('Sent incomplete image'), lambda text: None)


def test_missing_last_flag_does_not_fall_back_to_end_of_stream():
    frame = [acquisition(0, line, 'flag') for line in range(128)]
    with pytest.raises(ValueError, match='without LAST_IN_SLICE'):
        stream.stream_frames(frame, 'flag', 128, 20, lambda *args: pytest.fail('Sent unflagged image'), lambda text: None)


def test_slice_mode_ignores_last_in_slice_flag():
    sent = []
    def incoming():
        for line in range(128):
            yield acquisition(0, line, 'slice', last=True)
            assert not sent
        yield None
    stream.stream_frames(incoming(), 'slice', 128, 1, lambda frame, index: sent.append(index), lambda text: None)
    assert sent == [0]
