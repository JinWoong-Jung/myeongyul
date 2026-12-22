"""Validate packaged results and SHA-256. Research failures remain explicit in the verification matrix."""
from model62 import *
import hashlib,re
from urllib.parse import unquote
from PIL import Image
import torch
import cadquery as cq
def digest(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()
def main():
    checks=[]
    def test(id,scope,title,ok,detail):
        checks.append(dict(id=id,scope=scope,check=title,status="PASS" if ok else "FAIL",evidence=str(detail)))
    reg=readcsv(OUT/"data/simulation_case_registry.csv");ep={r["case_id"]:r for r in readcsv(OUT/"data/episode_summary.csv")}
    plan=json.loads((OUT/"evidence/case_plan.json").read_text());keys=set(ep);count=len(keys)
    test("Q01","package","unique case IDs, complete registration",len(reg)==count==len(plan) and len({r["case_id"] for r in reg})==count,count)
    joints=readcsv(OUT/"data/joint_load_summary.csv")
    test("Q02","calculation","13 named joint rows per case",len(joints)==13*count and {(r["case_id"],r["joint"]) for r in joints}=={(k,j) for k in keys for j in names},len(joints))
    qref=OUT/"models/V1_policy_aligned.xml";ref=mj.MjModel.from_xml_path(str(qref));d=mj.MjData(ref);mj.mj_forward(ref,d)
    base_anchor=d.xanchor.copy(); base_axis=d.xaxis.copy();mm=[];mech=readcsv(OUT/"data/package_cost_and_mass.csv")
    for row in mech:
        k=row["pack"];m=mj.MjModel.from_xml_path(str(qref if k=="S0" else OUT/"models"/(k+".xml")));d=mj.MjData(m);mj.mj_forward(m,d)
        target=np.array([float(row["com_neutral_"+c+"_mm"]) for c in "xyz"])
        mm.append(dict(pack=k,mass_error_g=abs(m.body_mass.sum()-float(row["whole_kg"]))*1000,
                 com_error_mm=max(abs(d.subtree_com[0]*1000-target)),axis_error=abs(d.xaxis-base_axis).max(),
                 anchor_error_m=abs(d.xanchor-base_anchor).max(),positive_principal_inertias=bool((m.body_inertia[1:]>0).all()),
                 joints=m.njnt,actuators=m.nu,valid_triangle=bool((m.body_inertia[1:].sum(1)>=2*m.body_inertia[1:].max(1)-1e-10).all())))
    writecsv(OUT/"evidence/recompiled_models.csv",mm)
    test("Q03","model","all XMLs compile; masses, CoM, hinge axes, anchors, inertias",all(r["mass_error_g"]<1e-6 and r["com_error_mm"]<1e-5 and r["axis_error"]<1e-12 and r["anchor_error_m"]<1e-12 and r["valid_triangle"] and r["positive_principal_inertias"] and r["actuators"]==15 for r in mm),f"{len(mm)} models")
    pol=ref.site("imu").id;pcb=ref.site("pcb_imu").id;d=mj.MjData(ref);mj.mj_forward(ref,d)
    A=d.site_xmat[pol].reshape(3,3);B=d.site_xmat[pcb].reshape(3,3);z=B.T@A
    mirr=all(np.allclose(ref.jnt_axis[ref.joint("l_"+x).id],-ref.jnt_axis[ref.joint("r_"+x).id]) for x in ("hip_roll","ankle_roll"))
    test("Q04","model","PCB/policy IMU 90deg same origin, mirrored roll, 25 physical distance/contact pairs",np.allclose(z,[[0,1,0],[-1,0,0],[0,0,1]]) and np.allclose(d.site_xpos[pol],d.site_xpos[pcb]) and mirr and all(ref.sensor(f"cad_gap_{i}").id>=0 and ref.sensor(f"cad_hit_{i}").id>=0 for i in range(25)),f"{ref.nmesh} collision meshes; 25 pairs")
    net=torch.jit.load(str(WORK/"pi5_xc430.jit")).eval()
    with torch.inference_mode():y=net(torch.zeros(1,52))
    test("Q05","policy","52 observations to 13 finite actions",tuple(y.shape)==(1,13) and bool(torch.isfinite(y).all()),"frozen TorchScript including normalization")
    tr=[];ge=0
    for p in (OUT/"traces").glob("*.npz"):
        with np.load(p) as a:
            if p.stem.endswith("_ground"):
                ge+=1;k=str(a["case_id"]);assert k in keys and len(a["time_s"])==round(float(ep[k]["duration_s"])/dt)
                continue
            e=ep[p.stem];n=len(a["q"]);i=500 if n>1000 else 0
            w=a["rpy"][i:-1,2];dp=np.diff(a["com"][i:,:2],axis=0)
            v=np.mean(dp[:,0]*np.cos(w)+dp[:,1]*np.sin(w))/dt
            tr.append(dict(case_id=p.stem,n=n,speed_error_m_s=abs(v-float(e["vx_m_s"])),applied_clip_max_error_Nm=np.abs(np.clip(a["raw"],a["lower"],a["upper"])-a["applied"]).max(),
                joint_order=bool(list(a["joint_names"])==names),seconds_error_s=abs(n*dt-float(e["duration_s"])),period_error_s=np.max(abs(np.diff(a["time_s"])-dt))))
    writecsv(OUT/"evidence/trace_checks.csv",tr)
    test("Q06","new simulation","500 Hz core traces, clipped torque, time and speed agree",all(r["speed_error_m_s"]<2e-6 and r["applied_clip_max_error_Nm"]<2e-5 and r["joint_order"] and r["seconds_error_s"]<1e-6 and r["period_error_s"]<3e-6 for r in tr),f"{len(tr)} primary + {ge} ground details")
    repro=[];old=BASE/"data/episode_summary.csv"
    if old.exists():
        oldrows={r["case_id"]:r for r in readcsv(old)}
        for lead,cmd in product((0,1),(.2,.45)):
            oc=f"v1_rep_nominal_pi5_xc430_{lead}_11_both_f{round(cmd*100)}_20_neutral";nc=f"legacy_S0_stock_1.5_{cmd}_20_{lead}_rep_nominal_11_both_neutral_continue"
            a=oldrows[oc];b=ep[nc];record=dict(previous=oc,case_id=nc,old_m_s=float(a["com_forward_m_s"]),new_m_s=float(b["vx_m_s"]),speed_error_m_s=abs(float(a["com_forward_m_s"])-float(b["vx_m_s"])))
            if (BASE/"traces"/(oc+".npz")).is_file() and (OUT/"traces"/(nc+".npz")).is_file():
                with np.load(BASE/"traces"/(oc+".npz")) as p,np.load(OUT/"traces"/(nc+".npz")) as q:
                    for f in ("q","dq","raw","applied","com","contact"):record[f+"_max_abs_error"]=float(abs(p[f]-q[f]).max())
            repro.append(record)
        writecsv(OUT/"evidence/previous_reproduction.csv",repro)
    else:repro=readcsv(OUT/"evidence/previous_reproduction.csv")
    test("Q07","reproduction","two leads, two speeds agree with Part 6.1",len(repro)==4 and max(float(r["speed_error_m_s"]) for r in repro)<1e-5 and all(float(r.get("q_max_abs_error") or 0)<1e-5 for r in repro),f"{len(repro)} episodes")
    fields=("mesh_vert","mesh_face","mesh_vertadr","geom_dataid","geom_pos","geom_quat","geom_contype","geom_conaffinity","body_mass","body_ipos","body_inertia","body_iquat","jnt_axis","jnt_pos","site_pos","site_quat","actuator_gear","sensor_objid")
    original=BASE/"models/V1_policy_aligned.xml"
    if original.is_file():
        oldmodel=mj.MjModel.from_xml_path(str(original))
        ident=[dict(field=f,equal=bool(np.array_equal(getattr(oldmodel,f),getattr(ref,f))),original_xml_sha256=digest(original),packaged_xml_sha256=digest(qref)) for f in fields]
        writecsv(OUT/"evidence/aligned_model_identity.csv",ident)
    else:ident=readcsv(OUT/"evidence/aligned_model_identity.csv")
    test("Q16","model","Part 6.1 physical arrays identical after sharing equal mesh payloads",all(str(r["equal"])=="True" for r in ident),f"{len(ident)} arrays")
    from experiment import config,run,cid
    probe=config(pack="K210",cmd=.422,seconds=20)
    R,st,tor,m=run(probe)
    with np.load(OUT/"traces"/(cid(probe)+".npz")) as saved:
        delta=max(float(abs(R[k]-saved[k]).max()) for k in ("q","dq","applied","com","raw","section"))
    test("Q17","reproduction","packaged model and actor replay vs delivered 500 Hz trace",st=="complete" and delta<1e-5,f"max numeric difference {delta:.9g}")
    st=readcsv(OUT/"data/static_posture_map.csv");ok=[r for r in st if r["ok"]=="True"]
    test("Q08","calculation","static equilibria and explicit infeasible requests",len(st)==122 and len(ok)==120 and max(float(r["root_residual_SI"]) for r in ok)<1e-5,"120 equilibria; +10/+15 mm recorded infeasible")
    cad=[]
    for p in (OUT/"CAD").glob("*.step"):
        a=cq.importers.importStep(str(p)).val();cad.append(dict(file=p.name,solids=len(a.Solids()),valid=bool(a.isValid()),volume_mm3=a.Volume()))
    writecsv(OUT/"evidence/step_reopen.csv",cad)
    test("Q09","CAD","review STEP files reopen as valid solids",len(cad)==3 and all(r["valid"] and r["solids"]>1 for r in cad),len(cad))
    c=readcsv(OUT/"data/final_candidate_summary.csv");pairs=readcsv(OUT/"data/motor_package_registry.csv")
    from catalogue import PRICE
    test("Q10","budget","no duplicate waist or shoulder, lower price recomputes",all(len([r for r in pairs if r["pack"]==g["pack"]])==15 and sum(PRICE[r["code"]] for r in pairs if r["pack"]==g["pack"] and r["role"]=="13-axis policy")==int(g["lower_13_motor_KRW"]) for g in mech),"13 lower incl waist; two shoulder motors included in upper BOM")
    core=[r for r in c if r["candidate_id"] in ("K210","KA","KR","KRP")]
    test("Q11","new simulation","target at both leads, 20 s",all(int(r["complete_20s"])==2 and float(r["min_actual_m_s"])>=.2 for r in core),[r["candidate_id"] for r in core])
    stop=readcsv(OUT/"data/safe_stop_screening.csv");ks={r["candidate_id"] for r in core}
    pick=lambda event:[r for r in stop if r["pack"] in ks and r["condition"]==event and r["seed"]=="11" and ((event=="command_stop" and r["seconds"]=="18") or (r["response"]=="staged" and r["seconds"]=="14"))]
    planned=pick("command_stop");large=pick("push_large")
    test("Q12","new simulation","planned stop control",len(planned)==8 and all(r["safe_stop"]=="True" for r in planned),f"{sum(r['safe_stop']=='True' for r in planned)}/{len(planned)}")
    checks.append(dict(id="R01",scope="research objective",check="large lateral push, balanced stop",status="NOT_MET",evidence=f"{sum(r['safe_stop']=='True' for r in large)}/{len(large)}; no certified stop distance"))
    checks.append(dict(id="R02",scope="CAD",check="complete original hip assembly with XM idler",status="CONDITIONAL",evidence="489.3 / 321.6 mm3 neutral hip roll/pitch overlap; knee and ankle pitch 0"))
    for id,detail in (("R03","branch current, voltage droop/regen, fuse trip and temperature"),("R04","actuator/brake maps, thermal continuous torque, material and fatigue"),("R05","gait robustness, controlled stopping, bearing load split and actual fit")):
        checks.append(dict(id=id,scope="hardware",check=detail,status="UNTESTED",evidence="no hardware trial"))
    for p in (OUT/"figures").glob("*.png"):
        with Image.open(p) as img:img.verify()
    vids=list((OUT/"videos").glob("*.gif"));test("Q13","package","scientific images and animated comparisons readable",len(vids)>=2 and all(Image.open(p).n_frames>1 for p in vids),f"{len(list((OUT/'figures').glob('*.png')))} figures, {len(vids)} animations")
    # The manifest and matrix are generated below and can be link targets.
    broken=[]
    for p in OUT.rglob("*.md"):
        for link in re.findall(r"\]\(([^)]+)\)",p.read_text(encoding="utf-8-sig")):
            if link.startswith(("https://","http://","#")):continue
            q=(p.parent/unquote(link.split("#")[0].strip("<>"))).resolve()
            if q not in (OUT/"file_manifest.csv",OUT/"Verification_Matrix.csv") and not q.exists():broken.append(p.name+" -> "+link)
    test("Q14","package","relative Markdown links resolve",not broken,broken or "all local links")
    files=[p for p in OUT.rglob("*") if p.is_file()]
    forbidden=[str(p.relative_to(OUT)) for p in files if any(x.lower() in ("__pycache__",".git",".venv","p4env",".cache",".aws") for x in p.parts) or p.suffix.lower() in (".pyc",".tmp",".b64",".zip",".pem",".key")]
    test("Q15","package","no caches, temporary copies or credentials by path/type",not forbidden,forbidden or "clean")
    writecsv(OUT/"Verification_Matrix.csv",checks)
    manifest=[dict(relative_path=p.relative_to(OUT).as_posix(),file_size_bytes=p.stat().st_size,sha256=digest(p),file_type=p.suffix.lower().lstrip(".")) for p in sorted(OUT.rglob("*")) if p.is_file() and p.name!="file_manifest.csv"]
    writecsv(OUT/"file_manifest.csv",manifest)
    bad=[r for r in checks if r["status"]=="FAIL"]
    print("cases",count,"traces",len(tr),"+",ge,"files incl manifest",len(manifest)+1,"MiB",round(sum(r["file_size_bytes"] for r in manifest)/2**20,1),"QA",bad,flush=True)
    if bad:raise SystemExit(1)
if __name__=="__main__":main()

