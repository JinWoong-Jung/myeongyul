"""Part 6.1 free-base equilibrium solver, using the bundled team pose utilities."""
from core_inputs import *
from scipy.optimize import minimize
sys.path.insert(0,str(ROOT/"scripts/reference"))
from sim import poses

def solve(m,qpos,stance):
    d=mj.MjData(m);d.qpos[:]=qpos;mj.mj_forward(m,d)
    sites=[m.site(f"{s}_sole_corner_{k}").id for s in stance for k in range(4)]
    p=d.site_xpos[sites]; c=d.subtree_com[0]
    A=np.vstack((np.ones(len(sites)),(p[:,:2]-c[:2]).T))
    b=np.array([1,0,0])
    x0=np.full(len(sites),1/len(sites))
    sol=minimize(lambda x:np.sum((x-x0)**2),x0,jac=lambda x:2*(x-x0),bounds=[(0,1)]*len(sites),
                 constraints=[dict(type="eq",fun=lambda x:A@x-b,jac=lambda x:A)],tol=1e-11)
    if not sol.success: raise ValueError("CoM projection outside selected support or force solve infeasible")
    forces=sol.x*m.body_mass.sum()*9.81
    reaction=np.zeros(m.nv)
    J=np.empty((3,m.nv))
    for f,j in zip(forces,sites):
        mj.mj_jacSite(m,d,J,None,j)
        reaction+=J[2]*f
    g=d.qfrc_bias-reaction
    return g,float(abs(g[:6]).max()),forces,p[:,2].ptp() if hasattr(p[:,2],"ptp") and np.__version__.startswith("1.") else np.ptp(p[:,2]),d


