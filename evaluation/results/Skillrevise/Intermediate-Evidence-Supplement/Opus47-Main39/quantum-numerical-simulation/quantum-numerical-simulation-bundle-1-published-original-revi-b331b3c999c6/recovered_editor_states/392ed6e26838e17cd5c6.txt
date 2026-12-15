"""Open Dicke model steady-state cavity Wigner functions for 4 loss cases."""
import numpy as np
from qutip import (destroy, qeye, tensor, spre, spost, sprepost,
                   super_tensor, steadystate, wigner, lindblad_dissipator,
                   piqs)

# ---- Model parameters ----
N = 4
w0 = 1.0
wc = 1.0
g = 2.0 / np.sqrt(N)
kappa = 1.0
n_max = 16  # cavity Fock cutoff

nds = piqs.num_dicke_states(N)

# ---- Operators ----
a_cav = destroy(n_max)
I_cav = qeye(n_max)
I_spin = qeye(nds)

jops = piqs.jspin(N)        # returns [jx, jy, jz]
jz = jops[2]
jp, jm = piqs.jspin(N, "+"), piqs.jspin(N, "-")

a_full = tensor(a_cav, I_spin)
jz_full = tensor(I_cav, jz)
jp_full = tensor(I_cav, jp)
jm_full = tensor(I_cav, jm)

H = (w0 * jz_full
     + wc * a_full.dag() * a_full
     + g * (a_full + a_full.dag()) * (jp_full + jm_full))

# Unitary part on composite space
L_H = -1j * (spre(H) - spost(H))

# Cavity dissipator lifted to composite space
L_cav = lindblad_dissipator(np.sqrt(kappa) * a_full)

# Cavity identity-superoperator for lifting spin Lindbladians
I_cav_super = sprepost(I_cav, I_cav)


def composite_liouvillian(spin_kwargs):
    """Build full Liouvillian for a given spin dissipator configuration."""
    dicke = piqs.Dicke(N, **spin_kwargs)
    L_spin = dicke.lindbladian()                       # on spin only
    L_spin_full = super_tensor(I_cav_super, L_spin)    # lift to composite
    return L_H + L_cav + L_spin_full


# ---- Four loss cases ----
cases = {
    1: {"dephasing": 0.01, "pumping": 0.1},
    2: {"dephasing": 0.01, "emission": 0.1},
    3: {"dephasing": 0.01, "emission": 0.1, "collective_pumping": 0.1},
    4: {"dephasing": 0.01, "emission": 0.1, "collective_emission": 0.1},
}

# ---- Wigner grid ----
xvec = np.linspace(-6.0, 6.0, 1000)
pvec = np.linspace(-6.0, 6.0, 1000)
dx = xvec[1] - xvec[0]
dp = pvec[1] - pvec[0]


def solve_case(idx, spin_kwargs):
    print(f"\n=== Case {idx}: {spin_kwargs} ===")
    L = composite_liouvillian(spin_kwargs)
    print(f"  Liouvillian shape: {L.shape}")

    try:
        rho_ss = steadystate(L, method="iterative-gmres",
                             use_precond=True, use_rcm=True, use_wbm=True)
        used = "iterative-gmres"
    except Exception as e:
        print(f"  iterative-gmres failed ({e}); trying power")
        try:
            rho_ss = steadystate(L, method="power",
                                 use_precond=True, use_rcm=True, use_wbm=True)
            used = "power"
        except Exception as e2:
            print(f"  power failed ({e2}); using direct")
            rho_ss = steadystate(L, method="direct")
            used = "direct"
    print(f"  solved via: {used};  tr(rho)={rho_ss.tr():.6f}")

    # Trace out the spin (subsystem index 0 = cavity)
    rho_cav = rho_ss.ptrace(0)
    print(f"  tr(rho_cav)={rho_cav.tr():.6f}")

    # Wigner function: W has shape (len(pvec), len(xvec)); rows = p, cols = x
    W = wigner(rho_cav, xvec, pvec)
    norm = W.sum() * dx * dp
    print(f"  shape={W.shape}, integral(W dx dp)={norm:.6f}")

    out = f"/root/{idx}.csv"
    np.savetxt(out, W, delimiter=",")
    # Post-write verification
    W_rl = np.loadtxt(out, delimiter=",")
    assert W_rl.shape == (len(pvec), len(xvec)), W_rl.shape
    assert abs(W_rl.sum() * dx * dp - 1.0) < 1e-2, W_rl.sum() * dx * dp
    print(f"  wrote {out}  (reload shape {W_rl.shape}, norm {W_rl.sum()*dx*dp:.6f})")


for i, kw in cases.items():
    solve_case(i, kw)

print("\nAll cases done.")
