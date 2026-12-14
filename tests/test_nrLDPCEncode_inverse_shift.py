import numpy as np

from py3gpp.nrLDPCEncode import _check_cw, _load_basegraph, nrLDPCEncode


def test_bg1_inverse_shift_zc104():
    # TS 38.212, Tables 5.3.2-1 and 5.3.2-2: i_LS=6, V[1, 22]=105.
    zc = 104
    cbs = np.zeros((22 * zc, 1), dtype=np.int8)
    cbs[0, 0] = 1

    out = nrLDPCEncode(cbs, 1, algo="thangaraj")
    full = np.concatenate((cbs[:2 * zc, 0], out[:, 0]))
    assert _check_cw(_load_basegraph(6, 1), zc, full)
    np.testing.assert_array_equal(out, nrLDPCEncode(cbs, 1, algo="sionna"))
