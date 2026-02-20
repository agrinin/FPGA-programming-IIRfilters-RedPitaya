###############################################################################
# pyrpl - DSP servo controller for quantum optics with the RedPitaya
# Copyright (C) 2014-2016 Leonhard Neuhaus (neuhaus@spectro.jussieu.fr)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.
###############################################################################

"""
IIR filter theory and coefficient computation.
Adapted from PyRPL for standalone IIR filter GUI.
"""

import numpy as np
import scipy.signal as sig

logger = None  # Can be set to logging.getLogger(__name__) if needed

def sos2zpk(sos):
    """
    Return zeros, poles, and gain of a series of second-order sections
    """
    sos = np.asarray(sos)
    n_sections = sos.shape[0]
    z = np.empty(n_sections*2, np.complex128)
    p = np.empty(n_sections*2, np.complex128)
    k = 1.
    for section in range(n_sections):
        b, a = sos[section, :3], sos[section, 3:]
        while b[0] == 0:
            b = b[1:]
        zpk = sig.tf2zpk(b, a)
        z[2*section:2*(section+1)] = zpk[0]
        p[2*section:2*(section+1)] = zpk[1]
        k *= zpk[2]
    return z, p, k

def freqs(sys, w):
    """
    Compute frequency response of a zpk system at frequencies.
    
    Parameters:
    -----------
    sys: (zeros, poles, k)
        zeros and poles both in rad/s, k is the actual coefficient
    w: np.array
        frequencies in rad/s
    
    Returns:
    --------
    np.array(..., dtype=complex) with the response
    """
    z, p, k = sys
    s = np.array(w, dtype=np.complex128) * 1j
    h = np.full(len(s), k, dtype=np.complex128)
    for i in range(max([len(z), len(p)])):
        try:
            h *= s - z[i]
        except IndexError:
            pass
        try:
            h /= s - p[i]
        except IndexError:
            pass
    return h

def freqs_rp(r, p, c, w):
    """ same as freqs, but takes a list of residues and poles"""
    h = np.full(len(w), c, dtype=np.complex128)
    for i in range(len(p)):
        h += freqs(([], [p[i]], r[i]), w)
    return h

def residues(z, p, k):
    """
    Residue method (Heaviside Cover-up method) for partial fraction expansion.
    
    Returns:
    --------
    (a, c): residues and constant term
    """
    if len(np.unique(p)) < len(p):
        raise ValueError("residues() received a list of poles where some "
                         "values appear twice.")
    if len(p) > len(z):
        c = 0
    elif len(p) == len(z):
        c = k
    else:
        raise ValueError("Specified transfer function is not proper!")
    
    a = np.full(len(p), k, dtype=np.complex128)
    for i in range(len(a)):
        for j in range(len(p)):
            try:
                a[i] *= p[i] - z[j]
            except IndexError:
                pass
            if i != j:
                a[i] /= p[i] - p[j]
    return a, c

def cont2discrete(r, p, c, dt=8e-9):
    """Transform residue and pole from continuous to discrete time"""
    r = np.asarray(r, dtype=np.complex128) * dt
    p = np.exp(np.asarray(p, dtype=np.complex128) * dt)
    return r, p, c

def discrete2cont(r, p, c, dt=8e-9):
    """Transform residues and poles from discrete time to continuous"""
    r = np.array(r, dtype=np.complex128) / dt
    p = np.log(np.array(p, dtype=np.complex128)) / dt
    return r, p, c

def bodeplot(data, xlog=True, ax=None):
    """
    Plot a Bode plot of the data.
    
    Parameters:
    -----------
    data: list of tuples (f, tf[, label])
        f: frequencies
        tf: complex transfer data
        label: optional label
    xlog: bool
        sets xaxis to logscale
    ax: matplotlib axes (optional)
        if provided, plots on these axes
    """
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        raise ImportError("matplotlib is required for bodeplot")
    
    if ax is None:
        fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True)
    else:
        ax1, ax2 = ax
    
    labels = []
    newdata = []
    for item in data:
        if len(item) == 3:
            f, tf, label = item
            labels.append(label)
        else:
            f, tf = item
            labels.append("")
        newdata.append((f, tf))
    
    for i, (f, tf) in enumerate(newdata):
        label = labels[i] if i < len(labels) else ""
        ax1.plot(f, np.log10(np.abs(tf)) * 20, label=label)
        ax2.plot(f, np.angle(tf, deg=True))
    
    if xlog:
        ax1.set_xscale('log')
        ax2.set_xscale('log')
    
    ax1.set_ylabel('Magnitude [dB]')
    ax2.set_xlabel('Frequency [Hz]')
    ax2.set_ylabel('Phase [deg]')
    
    if any(labels):
        ax1.legend(loc='best', framealpha=0.5)
    
    plt.tight_layout()
    return ax1, ax2


class IirFilter(object):
    """
    Computes coefficients and predicts transfer functions of an IIR filter.
    """
    
    def __init__(self,
                 zeros,
                 poles,
                 gain,
                 loops=None,
                 dt=8e-9,
                 minloops=4,
                 maxloops=1023,
                 iirstages=16,
                 totalbits=32,
                 shiftbits=29,
                 tol=1e-3,
                 frequencies=None,
                 inputfilter=0,
                 moduledelay=5):
        self._sys = zeros, poles, gain
        self.loops = loops
        self.dt = dt
        self.minloops = minloops
        self.maxloops = maxloops
        self.iirstages = iirstages
        self.totalbits = totalbits
        self.shiftbits = shiftbits
        self.tol = tol
        if frequencies is not None:
            self._frequencies = np.asarray(frequencies, dtype=np.complex128)
        else:
            self._frequencies = np.logspace(1, 7, 1001)
        if inputfilter is None:
            self.inputfilter = 0
        else:
            self.inputfilter = inputfilter
        self.moduledelay = moduledelay
        _ = self.coefficients  # compute coefficients immediately
    
    @property
    def sys(self):
        return self._sys
    
    @property
    def frequencies(self):
        return self._frequencies
    
    @frequencies.setter
    def frequencies(self, value):
        self._frequencies = np.asarray(value, dtype=np.complex128)
    
    @property
    def proper_sys(self):
        """Make sure system is strictly proper and complex poles/zeros have conjugate partners."""
        if hasattr(self, '_proper_sys'):
            return self._proper_sys
        zeros, poles, gain = self.sys
        loops = self.loops
        minloops, maxloops, iirstages, tol = self.minloops, self.maxloops, \
            self.iirstages, self.tol
        
        # Part 1: ensure each complex pole/zero has a conjugate partner
        results = []
        looplist = []
        for data in [zeros, poles]:
            actloops = 0
            data = list(data)
            gooddata = []
            while data:
                datum = data.pop()
                gooddata.append(datum)
                if np.imag(datum) == 0:
                    actloops += 0.5
                else:
                    actloops += 1
                    found = False
                    for candidate in data:
                        if np.abs(np.conjugate(datum) - candidate) < tol:
                            gooddata.append(data.pop(data.index(candidate)))
                            found = True
                            break
                    if not found:
                        gooddata.append(np.conjugate(datum))
            results.append(gooddata)
            looplist.append(actloops)
        zeros, poles = results[0], results[1]
        
        # Part 2: ensure strictly proper
        actloops = looplist[1]
        if len(zeros) - len(poles) >= 0:
            actloops += (len(zeros) - len(poles) + 1) * 0.5
        actloops = int(np.ceil(actloops))
        if actloops > iirstages:
            raise Exception("Error: desired filter order is too high to be implemented.")
        if actloops < minloops:
            actloops = minloops
        if loops is None:
            loops = actloops
        elif loops < actloops:
            if logger:
                logger.warning("Cannot implement filter with %s loops. Minimum of %s is needed!", loops, actloops)
            loops = actloops
        if loops > maxloops:
            if logger:
                logger.info("Maximum loops number is %s. This value will be tried instead of specified value %s.", maxloops, loops)
            loops = maxloops
        
        extrapole = -125e6 / loops / 2
        while len(zeros) > len(poles):
            poles.append(extrapole)
            extrapole /= 2
        
        self.loops = loops
        self._proper_sys = (zeros, poles, gain)
        return self._proper_sys
    
    @property
    def rescaled_sys(self):
        """Rescale poles and zeros with 2pi and return prefactor for DC-gain."""
        if hasattr(self, '_rescaled_sys'):
            return self._rescaled_sys
        zeros, poles, gain = self.proper_sys
        zeros = [zz * 2 * np.pi for zz in zeros]
        poles = [pp * 2 * np.pi for pp in poles]
        k = gain
        for pp in poles:
            if pp != 0:
                k *= np.abs(pp)
        for zz in zeros:
            if zz != 0:
                k /= np.abs(zz)
        self._rescaled_sys = zeros, poles, k
        return self._rescaled_sys
    
    @property
    def coefficients(self):
        """Compute and return IIR filter coefficients."""
        if hasattr(self, '_coefficients'):
            return self._coefficients
        
        zeros, poles, gain = self.proper_sys
        z, p, k = self.rescaled_sys
        
        # Transform to discrete time
        zd = np.exp(np.asarray(z, dtype=np.complex128)*self.dt*self.loops)
        pd = np.exp(np.asarray(p, dtype=np.complex128)*self.dt*self.loops)
        rd, cd = residues(zd, pd, k)
        
        self.rp_discrete = rd, pd, cd
        
        # Convert to biquad coefficients
        coefficients = self.rp2coefficients(rd, pd, cd, tol=self.tol)
        coefficients = self.minimize_delay(coefficients)
        self._coefficients = coefficients
        _ = self.finiteprecision()
        return coefficients
    
    def rp2coefficients(self, r, p, c, tol=0):
        """Pair residues and poles into second-order sections."""
        N = int(np.ceil(float(len(p)) / 2.0))
        if c != 0:
            N += 1
        if N == 0:
            coefficients = np.zeros((1, 6), dtype=np.float64)
            coefficients[0, 0] = 0
            coefficients[:, 3] = 1.0
            return coefficients
        
        coefficients = np.zeros((N, 6), dtype=np.float64)
        coefficients[0, 0] = 0
        coefficients[:, 3] = 1.0
        
        rc = list(r)
        pc = list(p)
        complexp = []
        complexr = []
        realp = []
        realr = []
        
        while len(pc) > 0:
            pp = pc.pop(0)
            rr = rc.pop(0)
            if np.imag(pp) == 0:
                realp.append(pp)
                realr.append(rr)
            else:
                diff = np.abs(np.asarray(pc) - np.conjugate(pp))
                index = np.argmin(diff)
                if diff[index] > tol:
                    if logger:
                        logger.warning("Conjugate partner for pole %s deviates from expected value by %s > %s",
                                     pp, diff[index], tol)
                complexp.append((pp + np.conjugate(pc.pop(index))) / 2.0)
                complexr.append((rr + np.conjugate(rc.pop(index))) / 2.0)
        
        complexp = np.asarray(complexp, dtype=np.complex128)
        complexr = np.asarray(complexr, dtype=np.complex128)
        # Denominator sign: FPGA implements y = a1*y[n-1] + a2*y[n-2] + ... so H(z) = num/(1 - a1*z^-1 - a2*z^-2).
        # Pole at z = p_d requires a1 = p_d (first-order). Use +1 so a1, a2 match standard form (lowpass = positive real pole).
        invert = 1.0
        
        coefficients[:len(complexp), 0] = 2.0 * np.real(complexr)
        coefficients[:len(complexp), 1] = -2.0 * np.real(complexr * np.conjugate(complexp))
        coefficients[:len(complexp), 4] = 2.0 * np.real(complexp) * invert
        coefficients[:len(complexp), 5] = -1.0 * np.abs(complexp) ** 2 * invert
        
        if len(realp) % 2 != 0:
            realp.append(0)
            realr.append(0)
        realp = np.asarray(np.real(realp), dtype=np.float64)
        realr = np.asarray(np.real(realr), dtype=np.float64)
        
        for i in range(len(realp) // 2):
            p1, p2 = realp[2 * i], realp[2 * i + 1]
            r1, r2 = realr[2 * i], realr[2 * i + 1]
            coefficients[len(complexp)+i, 0] = r1 + r2
            coefficients[len(complexp)+i, 1] = -r1 * p2 - r2 * p1
            coefficients[len(complexp)+i, 4] = (p1 + p2) * invert
            coefficients[len(complexp)+i, 5] = (-p1 * p2) * invert
        
        if c != 0:
            coefficients[-1, 0] = c
        return coefficients
    
    def minimize_delay(self, coefficients=None):
        """Minimize delay by rearranging biquads (highest frequency poles get minimum delay)."""
        if coefficients is None:
            coefficients = self.coefficients
        ranks = list()
        for c in list(coefficients):
            if (c[0:3] == 0).all():
                ranks.append(0)
            else:
                z, p, k = sos2zpk([c])
                ppp = [np.abs(np.log(pp)) for pp in p if pp != 0]
                if not ppp:
                    f = 1e20
                else:
                    f = np.max(ppp)
                ranks.append(f)
        newcoefficients = [c for (rank, c) in
                          sorted(zip(ranks, list(coefficients)),
                                key=lambda pair: -pair[0])]
        return np.array(newcoefficients)
    
    def finiteprecision(self, coeff=None, totalbits=None, shiftbits=None):
        """Round coefficients to FPGA fixed-point precision."""
        if coeff is None:
            coeff = self.coefficients
        if totalbits is None:
            totalbits = self.totalbits
        if shiftbits is None:
            shiftbits = self.shiftbits
        res = coeff * 0 + coeff
        for x in np.nditer(res, op_flags=['readwrite']):
            xr = np.round(x * 2 ** shiftbits)
            xmax = 2 ** (totalbits - 1)
            if xr == 0 and xr != 0:
                if logger:
                    logger.warning("One value was rounded off to zero: Increase shiftbits in fpga design if this is a problem!")
            elif xr > xmax - 1:
                xr = xmax - 1
                if logger:
                    logger.warning("One value saturates positively: Increase totalbits or decrease gain!")
            elif xr < -xmax:
                xr = -xmax
                if logger:
                    logger.warning("One value saturates negatively: Increase totalbits or decrease gain!")
            x[...] = 2 ** (-shiftbits) * xr
        return res
    
    @property
    def coefficients_rounded(self):
        if hasattr(self, '_fcoefficients'):
            return self._fcoefficients
        self._fcoefficients = self.finiteprecision()
        return self._fcoefficients
    
    def tf_continuous(self, frequencies=None):
        """Return continuous transfer function."""
        if frequencies is None:
            frequencies = self.frequencies
        frequencies = np.asarray(frequencies, dtype=np.float64)
        h = freqs(self.rescaled_sys, frequencies * 2 * np.pi)
        return h * self.tf_inputfilter(frequencies=frequencies)
    
    def tf_inputfilter(self, inputfilter=None, frequencies=None):
        """Input anti-aliasing filter and delay model."""
        moduledelay = self.moduledelay + self.loops / 2.0
        if inputfilter is None:
            inputfilter = self.inputfilter
        if frequencies is None:
            frequencies = self.frequencies
        frequencies = np.asarray(frequencies, dtype=complex)
        try:
            len(inputfilter)
        except:
            inputfilter = [inputfilter]
        tf = frequencies*0 + 1.0
        for f in inputfilter:
            if f > 0:  # lowpass
                tf /= (1.0 + 1j * frequencies / f)
                moduledelay += 1
            elif f < 0:  # highpass
                tf /= (1.0 + 1j * f / frequencies)
                moduledelay += 2
        delay = moduledelay * self.dt
        tf *= np.exp(-1j*delay*frequencies*2*np.pi)
        return tf
    
    def tf_final(self, frequencies=None):
        """Return final transfer function (discrete with FPGA precision)."""
        if frequencies is None:
            frequencies = self.frequencies
        frequencies = np.asarray(frequencies, dtype=np.float64)
        fcoefficients = self.coefficients_rounded
        
        # Compute discrete transfer function
        w = frequencies * 2 * np.pi * self.dt * self.loops
        z = np.exp(1j * w)
        h = np.ones(len(w), dtype=np.complex128)
        
        for c in fcoefficients:
            b0, b1, _, _, a1, a2 = c
            num = b0 + b1 / z
            den = 1.0 - a1 / z - a2 / (z * z)
            h *= num / den
        
        return h * self.tf_inputfilter(frequencies=frequencies)
    
    @property
    def sampling_frequency(self):
        return 1.0 / (self.dt * self.loops)
