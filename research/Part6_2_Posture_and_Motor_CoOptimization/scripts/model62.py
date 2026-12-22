"""Part 6.2. Change only the measured casing inertials, sole response and external servo envelope."""
from pathlib import Path
import sys
OUT = Path(__file__).resolve().parents[1]
BASE = OUT.parent / "Part6_0_1_Simulation_and_Joint_Load_Analysis"
from core_inputs import (np, mj, ET, json, lru_cache, product, readcsv, writecsv, names, home, dt,
                          audit, WORK, P5, tensor, pa, pointmass, addresses, initial)
TEMP = OUT.parent/"p62scratch"
SPEC = {  # mass g, stall Nm and A, no-load rpm at 11.1 V
    "XL": (57.2,1.4,1.3,57), "XC": (65.,1.7,1.3,65),
    "M210": (82.,2.7,2.1,70), "M350": (82.,3.8,2.1,43),
    "H150": (165.,6.9,4.2,50), "H270": (165.,10.,4.2,28)}
PACK = {
    "S0":{}, "KXC":{"knee":"XC"}, "K210":{"knee":"M210"}, "K350":{"knee":"M350"},
    "R350":{"hip_roll":"M350"}, "KR":{"knee":"M350","hip_roll":"M350"},
    "KRP":{"knee":"M350","hip_roll":"M350","hip_pitch":"M210"},
    "KRA":{"knee":"M350","hip_roll":"M350","ankle_pitch":"M210"},
    "KRfeet":{"knee":"M350","hip_roll":"M350","ankle_pitch":"M210","ankle_roll":"XC"},
    "KfastR":{"knee":"M210","hip_roll":"M350"},
    "KA":{"knee":"M210","ankle_pitch":"M210"}}
def motors(pkg):
    return [PACK[pkg].get(n[2:], "XC" if n.endswith(("hip_roll","ankle_pitch")) else "XL") for n in names]
def change_list(pkg):
    geom=readcsv(OUT/"evidence/legacy_check_4_motor_mass_location.csv")
    auditpos={r["axis"]:r for r in geom}
    for n,old,new in zip(names,motors("S0"),motors(pkg)):
        if old==new: continue
        axis=n[2:]; side=n[:1]; r=auditpos[axis]
        world=np.asarray(json.loads(r["step_servo_centroid_wcs_mm"]))/1000
        if side=="r":world[0]*=-1
        link=side+r["sim_mix_body"][1:]
        dm=(SPEC[new][0]-SPEC[old][0])/1000
        # minor fittings mass allowance per replaced actuator; fixed to the same casing carrier.
        fit=.002 if new.startswith("M") else .0008
        dims=np.array({"hip_roll":[28.5,34,46.5],"hip_pitch":[34,28.5,46.5],
                       "knee":[34,46.5,28.5],"ankle_pitch":[34,28.5,46.5],
                       "ankle_roll":[28.5,34,46.5]}[axis])/1000
        yield n,link,world,dm,fit,dm/12*np.diag(np.sum(dims*dims)-dims*dims)
def model(c,save=None):
    xml=ET.parse(OUT/"models/V1_policy_aligned.xml")
    mass=c.get("mass","rep")
    if mass in ("min","max"):
        for r in readcsv(P5/"data/link_inertial.csv"):
            if r["condition"]!=mass or r["battery"]!="BATPT":continue
            v=xml.find(".//body[@name='%s']/inertial"%r["link"])
            v.set("mass",str(float(r["mass_g"])/1000));v.set("pos"," ".join(map(str,json.loads(r["com_local_m"]))))
            v.set("fullinertia"," ".join(r[k] for k in ("Ixx","Iyy","Izz","Ixy","Ixz","Iyz")))
    cond=c.get("condition","nominal")
    if c.get("pose") in ("sole_soft","sole_firm"):
        for side in "lr":
            g=xml.find(".//geom[@name='%s_sole']"%side)
            g.set("priority","1");g.set("solref",".035 1" if c["pose"]=="sole_soft" else ".012 1")
    for p in xml.findall(".//mesh"):
        p.set("file", str((OUT/"models"/p.get("file")).resolve()))
    m=mj.MjModel.from_xml_string(ET.tostring(xml.getroot(),encoding="unicode"))
    d=mj.MjData(m);mj.mj_forward(m,d)
    if c.get("factor","both") in ("both","mass"):
        for n,b,p,dm,fit,I in change_list(c.get("pack","S0")):
            i=m.body(b).id; local=d.xmat[i].reshape(3,3).T@(p-d.xpos[i])
            pointmass(m,b,[(dm,local,I),(fit,local,0)])
    if "+" in mass:
        site,grams=mass.split("+")
        r=next(r for r in readcsv(P5/"data/added_mass_location.csv") if r["site"]==site and r["added_g"]==grams)
        b="head" if site=="head" else "torso"
        p=np.asarray(json.loads(r["point_mm"]))/1000-d.xpos[m.body(b).id]
        pointmass(m,b,[(int(grams)/1000,p,0)])
    rng=np.random.default_rng(c.get("seed",11))
    if cond in ("mild","harsh"):
        a,b=(.05,.001) if cond=="mild" else (.08,.002)
        for i in range(1,m.nbody):
            scale=1+rng.uniform(-a,a);m.body_mass[i]*=scale;m.body_inertia[i]*=scale
            m.body_ipos[i]+=rng.uniform(-b,b,3)
    if cond in ("mild","harsh","low_mu"):
        for n in ("floor","l_sole","r_sole"):
            m.geom_friction[m.geom(n).id,0]={"mild":.65,"harsh":.45,"low_mu":.25}[cond]
    if cond in ("rotor_low","rotor_high"):
        for n,_,_,_,_,_ in change_list(c["pack"]):
            dof=m.jnt_dofadr[m.joint(n).id];m.dof_armature[dof]*=.65 if cond=="rotor_low" else 1.5
    mj.mj_setConst(m,mj.MjData(m))
    if save:
        custom=xml.find("custom")
        if custom is None:custom=ET.SubElement(xml.getroot(),"custom")
        pack=c.get("pack","S0")
        ET.SubElement(custom,"text",name="motor_package",data=pack)
        ET.SubElement(custom,"text",name="motor_codes_policy_order",data=" ".join(motors(pack)))
        for e in xml.findall(".//body"):
            i=m.body(e.get("name")).id; v=e.find("inertial")
            v.attrib.clear()
            for k,val in (("mass",[m.body_mass[i]]),("pos",m.body_ipos[i]),("quat",m.body_iquat[i]),("diaginertia",m.body_inertia[i])):
                v.set(k," ".join(format(t,".15g") for t in val))
        for p in xml.findall(".//mesh"):
            p.set("file","collision_meshes/"+Path(p.get("file")).name)
        xml.write(save,encoding="utf-8",xml_declaration=True)
    return m

@lru_cache(None)
def envelope(pkg,voltage=11.024):
    # Graph voltage is not printed on the source images. Nominal 12 V used as reference.
    # Repeated endpoint held below measured rpm. Above measured rpm taper to catalogue free speed.
    grid=np.arange(0,1201)*.01
    rows=[]; holds=[]; speeds=[]
    for sku in motors(pkg):
        xy=np.loadtxt(OUT/"evidence"/("nt_"+sku+".csv"),delimiter=",",skiprows=1)[::-1]
        rpm=xy[:,1]*voltage/12
        nm=xy[:,0]*voltage/12
        free=max(SPEC[sku][3]*voltage/11.1,rpm[-1]+.1)
        rows.append(np.interp(grid*30/np.pi,np.r_[0,rpm,free],np.r_[nm[0],nm,0],right=0))
        holds.append(nm[0]);speeds.append(free*np.pi/30)
    return np.array(rows),np.array(holds),np.array(speeds)
def offsets(pose):
    delta=np.zeros(13)
    if pose in ("init","obs","out","extend","shallow","lean","deep","shift","combined"):
        k={"shallow":-6,"deep":4,"combined":-3,"lean":0,"shift":0}.get(pose,-3)
        delta[[4,10]]=k
        delta[[3,9]]=-k*.5+(2 if pose in ("lean","combined") else 0)
        delta[[5,11]]=-k*.5-(2 if pose in ("lean","combined") else 0)
    return np.radians(delta)

