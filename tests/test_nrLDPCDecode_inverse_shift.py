import numpy as np
import pytest

from py3gpp import nrLDPCDecode


@pytest.mark.parametrize("vectorize", [True, False])
def test_bg2_inverse_shift_zc18(vectorize):
    zc = 18
    # BG2, i_LS = 4, row 1 connects columns 0, 3..9, 11 and 12.
    # The first two columns are punctured. Only check 0 in this row
    # can send a nonzero message to column 0, and its sign is negative.
    llr = np.zeros((50, zc))
    llr[1:8] = 1
    llr[9, 0] = -1
    llr[10, 0] = 1

    decoded, _ = nrLDPCDecode(llr.reshape(-1, 1), 2, 1, Algorithm="Normalized min-sum", vectorize=vectorize)

    # V[1, 0] = 19 sends the message to bit 19 % 18 = 1, not an absent block.
    np.testing.assert_array_equal(np.flatnonzero(decoded), [1])
