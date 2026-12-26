import numpy as np
import pytest
from py3gpp.nrLDPCEncode import nrLDPCEncode
from py3gpp.nrCodeBlockSegmentLDPC import nrCodeBlockSegmentLDPC
from py3gpp.nrDLSCHInfo import nrDLSCHInfo
from py3gpp.nrCRCEncode import nrCRCEncode
from py3gpp.nrRateMatchLDPC import nrRateMatchLDPC
from py3gpp.nrRateRecoverLDPC import nrRateRecoverLDPC
from py3gpp.nrLDPCDecode import nrLDPCDecode
from py3gpp.nrCodeBlockDesegmentLDPC import nrCodeBlockDesegmentLDPC
from py3gpp.nrCRCDecode import nrCRCDecode

@pytest.mark.parametrize("K", [2560])
@pytest.mark.parametrize("C", [1, 2, 3])
@pytest.mark.parametrize("F", [36])
@pytest.mark.parametrize("bgn", [2])
def test_nrLDPCEncode(K, C, F, bgn):
    cbs = np.random.randint(2, size = (K - F, C))
    fillers = (-1) * np.ones((F, C))
    cbs = np.vstack((cbs, fillers))
    codedcbs_1 = nrLDPCEncode(cbs.copy(), bgn, algo = 'sionna')
    codedcbs_2 = nrLDPCEncode(cbs.copy(), bgn, algo = 'thangaraj')
    assert np.array_equal(codedcbs_1, codedcbs_2)

@pytest.mark.parametrize("algo", ["sionna", "thangaraj"])
def test_nrLDPCEncode_bg2_k640_roundtrip(algo):
    tbs = 552
    R = 120 / 1024

    info = nrDLSCHInfo(tbs, R)
    assert info["BGN"] == 2
    assert info["K"] == 640
    assert info["Zc"] == 64
    assert info["C"] == 1

    rng = np.random.default_rng(7)
    tb = rng.integers(0, 2, size=tbs, dtype=np.int8)
    tb_crc = nrCRCEncode(tb, info["CRC"])[:, 0].astype(np.int8)
    cbs = nrCodeBlockSegmentLDPC(tb_crc, info["BGN"])

    encoded = nrLDPCEncode(cbs, info["BGN"], algo=algo)
    assert encoded.shape == (info["N"], info["C"])

    # Both encoders can agree on a wrong lifting set. Check a noiseless round trip.
    matched = nrRateMatchLDPC(encoded, 4608, rv=0, mod="QPSK", nLayers=1)
    llrs = (1 - 2 * matched) * 50.0
    recovered = nrRateRecoverLDPC(llrs, tbs, R, rv=0, mod="QPSK", nLayers=1)
    decoded, _ = nrLDPCDecode(recovered, info["BGN"], maxNumIter=25)
    block, _ = nrCodeBlockDesegmentLDPC(decoded, info["BGN"], len(tb_crc))
    payload, crc_error = nrCRCDecode(block, info["CRC"])
    assert crc_error == 0
    np.testing.assert_array_equal(payload[:, 0], tb)

if __name__ == '__main__':
    bgn = 2
    C = 2
    K = 2560
    F = 36
    test_nrLDPCEncode(K, C, F, bgn)
    for algo in ("sionna", "thangaraj"):
        test_nrLDPCEncode_bg2_k640_roundtrip(algo)
