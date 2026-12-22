"""Catalogue data, 13-axis mapping, cost boundaries and link-level inertia ledgers."""
from model62 import *
from collections import Counter
SKU=dict(XL="XL430-W250-T",XC="XC430-W240-T",M210="XM430-W210-T",M350="XM430-W350-T",H150="XM540-W150-T",H270="XM540-W270-T",SH="XC330-T288-T")
PRICE=dict(XL=31900,XC=145200,M210=278300,M350=278300,H150=508200,H270=508200,SH=96800)
PART=dict(XL="0135",XC="0147",M210="0125",M350="0124",H150="0136",H270="0137",SH="0171")
GEAR=dict(XL=258.5,XC=245.22,M210=212.6,M350=353.5,H150=152.3,H270=272.5,SH=288.35)
def manual(s):return "https://emanual.robotis.com/docs/en/dxl/x/"+SKU[s][:-2].lower()+"/"
def write():
    for folder in ("models","data","figures","handoff","videos","CAD","evidence","project_state_proposal"):(OUT/folder).mkdir(exist_ok=True)
    specs=[];prices=[];curves=[];registry=[];cost=[];deltas=[];props=[]
    for sku,full in SKU.items():
        mass,stall,amps,rpm=SPEC.get(sku,(23,.92,.8,65))
        dims="20x34x26" if sku=="SH" else "33.5x58.5x44" if sku.startswith("H") else "28.5x46.5x34"
        spec=dict(code=sku,sku=full,mass_g=mass,size_width_height_depth_mm=dims,stall_Nm_11p1V=stall,stall_A_11p1V=amps,
             no_load_rpm_11p1V=rpm,ratio=GEAR[sku],min_V=6.5 if sku in ("XL","XC","SH") else 10,
             max_V=12 if sku in ("XL","SH") else 14.8,TTL_protocol="TTL half duplex 3-pin / Protocol 2.0",
             modes="position/velocity/PWM; current and current-based position" if sku not in ("XL","XC") else "position/velocity/PWM; load feedback",
             continuous_Nm="unspecified",allowable_radial_N_at10mm=40 if sku.startswith(("M","H")) else "",allowable_axial_N=20 if sku.startswith(("M","H")) else "",
             temp_range_C="-5..72" if sku=="XL" else "-5..70" if sku=="SH" else "-5..80",manual=manual(sku))
        specs.append(spec)
        prices.append(dict(code=sku,sku=full,item="902-"+PART[sku]+"-000",vendor="ROBOTIS KR",KRW_VAT_included_each=PRICE[sku],checked_KST="2026-12-10",
                        preparation_business_days=50 if sku=="M350" else 40,stock="delivery delay notice; allocatable quantity not confirmed",
                        shipping="pay at order; not quoted",url="https://www.robotis.com/shop/item.php?it_id=902-"+PART[sku]+"-000",
                        minimum_order_unit=1,horn_in_box=("HN11-N101" if sku in ("XL","XC") else "HN12-N101" if sku.startswith("M") else "HN13-N101" if sku.startswith("H") else "XC330 normal horn"),
                        cable_in_box="X3P JST-JST 180 mm; M-series also lists MOLEX-JST converter" if sku!="SH" else "TTL 180 mm",
                        accessories="idler/adapter fit by joint; retail single; verify screw length, horn version and populated harness"))
        if sku!="SH":
            for r in readcsv(OUT/"evidence"/("nt_"+sku+".csv")):
                curves.append(dict(code=sku,sku=full,graph_Nm=r["torque_nm"],graph_rpm=r["speed_rpm"],
                               scenario_11p024_Nm=float(r["torque_nm"])*11.024/12,scenario_11p024_rpm=float(r["speed_rpm"])*11.024/12,
                               voltage_scope="plot unlabelled, 12 V reference assumed; motoring only",source_graph_url="https://emanual.robotis.com/assets/images/dxl/x/"+full[:-2].lower().replace("-","_")+"_performance_graph.jpg"))
    base=model({});base_cost=sum(PRICE[x] for x in motors("S0"));upper=1257672
    for pack in PACK:
        mapping=motors(pack);n_change=sum(i!=j for i,j in zip(mapping,motors("S0")))
        for j,(n,sku) in enumerate(zip(names,mapping)):registry.append(dict(pack=pack,index=j,joint=n,code=sku,sku=SKU[sku],role="13-axis policy"))
        for side in "LR":registry.append(dict(pack=pack,index="",joint="gesture_"+side,code="SH",sku=SKU["SH"],role="upper BOM, separate command"))
        for j,b,p,dm,fit,I in change_list(pack):
            deltas.append(dict(pack=pack,joint=j,carrier=b,world_center_mm=json.dumps((p*1000).tolist()),motor_delta_g=dm*1000,fitting_allowance_g=fit*1000,intrinsic_delta_kgm2=json.dumps(I.tolist())))
        m=model(dict(pack=pack),save=(OUT/"models"/(pack+".xml")) if pack!="S0" else None)
        d=mj.MjData(m);mj.mj_forward(m,d);com=d.subtree_com[0].copy();inertia=np.zeros((3,3))
        for i in range(1,m.nbody):
            r=d.xmat[i].reshape(3,3);inertia+=r@tensor(m,i)@r.T+m.body_mass[i]*pa(d.xipos[i]-com)
            props.append(dict(pack=pack,link=m.body(i).name,kg=m.body_mass[i],local_com_m=json.dumps(m.body_ipos[i].tolist()),
                              local_inertia_kgm2=json.dumps(tensor(m,i).tolist())))
        mt=sum(PRICE[x] for x in mapping);fc=3500*n_change
        gusset=8000*sum(x!=y and n.endswith(("hip_roll","hip_pitch","ankle_roll")) for n,x,y in zip(names,mapping,motors("S0")))
        # Planning allowances, not quotations. No credit for undocumented stock.
        lower_known=33880+6400+4000+14250
        lo=lower_known+20000+10000+5000
        hi=lower_known+65000+35000+18000
        power_lo,power_hi=20000,85000
        structure_lo=fc;structure_hi=fc+4000*n_change+gusset
        cost.append(dict(pack=pack,lower_13_motor_KRW=mt,delta_motor_KRW=mt-base_cost,shoulder_pair_KRW=193600,
            all15_motor_KRW=mt+193600,lower_known_mount_KRW=lower_known,base_lower_print_fasten_sole_low_KRW=lo,base_lower_print_fasten_sole_high_KRW=hi,
            new_mount_low_KRW=structure_lo,new_mount_high_KRW=structure_hi,new_power_low_KRW=power_lo,new_power_high_KRW=power_hi,
            existing_upper_consumed_KRW=upper,existing_upper_from_zero_KRW=1304729,estimated_consumed_low_KRW=upper+mt+lo+structure_lo+power_lo,
            estimated_consumed_high_KRW=upper+mt+hi+structure_hi+power_hi,
            one_new_low_KRW=1314729+mt+lo+structure_lo+power_lo,one_new_high_KRW=1600675+mt+hi+structure_hi+power_hi,
            two_new_low_KRW=2555858+2*(mt+lo+structure_lo+power_lo),two_new_high_KRW=3090030+2*(mt+hi+structure_hi+power_hi),
            fixed_subtotal_upper_installed_plus_lower13_KRW=upper+mt,stock_credit_confirmed_KRW=0,
            conditional_credit_one_owned_Pi_SD_U2D2_KRW=395450,lower_mass_g=1332.10+(m.body_mass.sum()-base.body_mass.sum())*1000,
            whole_kg=m.body_mass.sum(),com_neutral_x_mm=com[0]*1000,com_neutral_y_mm=com[1]*1000,com_neutral_z_mm=com[2]*1000,
            motor_delta_g=sum((SPEC[s][0]-SPEC[o][0]) for s,o in zip(mapping,motors("S0"))),fixing_delta_g=sum(f*1000 for j,b,p,dm,f,I in change_list(pack)),
            neutral_full_I_kgm2=json.dumps(inertia.tolist()),open_power_upgrade_mass="excluded; optional distribution 15..80 g, converter redesign 40..160 g estimate"))
    for fn,rows in (("motor_specifications",specs),("motor_price_registry",prices),("motor_torque_speed_curves",curves),
                    ("motor_package_registry",registry),("motor_mass_inertia_delta",deltas),("link_mass_inertia",props),("package_cost_and_mass",cost)):
        writecsv(OUT/f"data/{fn}.csv",rows)
if __name__=="__main__":write()

