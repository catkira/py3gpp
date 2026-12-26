"""5G NR timing offset estimation via reference waveform correlation."""

import numpy as np
import scipy
from py3gpp import nrOFDMModulate


def nrTimingEstimate(
    carrier=None,
    waveform=None,
    refGrid=None,
    nrb=None,
    scs=None,
    initialNSlot=None,
    refInd=None,
    refSym=None,
    CyclicPrefix=None,
    Nfft=None,
    SampleRate=None,
    CarrierFrequency=0,
):
    del nrb, refInd, refSym
    ref_waveform, _ = nrOFDMModulate(
        grid=refGrid,
        scs=scs,
        initialNSlot=initialNSlot,
        CyclicPrefix=CyclicPrefix,
        SampleRate=SampleRate,
        Nfft=Nfft,
        carrier=carrier,
        CarrierFrequency=CarrierFrequency,
    )
    xcorr = scipy.signal.correlate(waveform, ref_waveform, "valid")
    index = np.argmax(np.abs(xcorr))
    return index
