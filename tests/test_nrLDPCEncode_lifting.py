import numpy as np
import pytest

from py3gpp.nrLDPCEncode import _check_cw, _load_basegraph, nrLDPCEncode


@pytest.mark.parametrize("algo", ["sionna", "thangaraj"])
@pytest.mark.parametrize(
    "bgn, zc, i_ls, num_bits",
    [
        (2, 18, 4, 104),  # 88 payload bits + CRC16, padded to K=180
        (2, 28, 3, 224),
        (2, 64, 0, 568),  # 552 payload bits + CRC16, padded to K=640
        (2, 80, 2, 784),
        (1, 24, 1, 520),
    ],
)
def test_ldpc_lifting_set(algo, bgn, zc, i_ls, num_bits):
    k = (22 if bgn == 1 else 10) * zc
    cbs = np.full((k, 1), -1, dtype=np.int8)
    cbs[:num_bits, 0] = np.random.default_rng(1).integers(0, 2, size=num_bits)
    encoded = nrLDPCEncode(cbs, bgn, algo=algo)

    # Both encoders share the set lookup. Check parity against the set
    # specified by TS 38.212 Table 5.3.2-1, not just against each other.
    np.testing.assert_array_equal(encoded[:k - 2 * zc], cbs[2 * zc:])
    full = np.concatenate((cbs[:2 * zc, 0], encoded[:, 0]))
    full[full == -1] = 0
    assert _check_cw(_load_basegraph(i_ls, bgn), zc, full)


@pytest.mark.parametrize("k, bgn", [(180, 3), (181, 2), (190, 2)])
def test_ldpc_invalid_base_graph_or_length(k, bgn):
    with pytest.raises(ValueError):
        nrLDPCEncode(np.zeros((k, 1), dtype=np.int8), bgn)
