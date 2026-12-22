// MuJoCo 3.14. Each worker owns independent mjData. Native loop matches replay62.py.
#define NOMINMAX
#include <windows.h>
#include <omp.h>
#include <mujoco/mujoco.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <cstdint>
#define API extern "C" __declspec(dllexport)
static decltype(&mj_step) stepfn;
static decltype(&mj_kinematics) kin;
static decltype(&mj_integratePos) integrate;
static decltype(&mj_geomDistance) dist;
static decltype(&mj_rnePostConstraint) rne;
static decltype(&mj_contactForce) forcefn;
static decltype(&mj_jac) jac;
API int bind_mj(const wchar_t* path) {
    auto lib=LoadLibraryW(path); if(!lib)return 0;
#define GET(var,name) var=reinterpret_cast<decltype(var)>(GetProcAddress(lib,#name)); if(!var)return 0
    GET(stepfn,mj_step); GET(kin,mj_kinematics); GET(integrate,mj_integratePos);
    GET(dist,mj_geomDistance); GET(rne,mj_rnePostConstraint); GET(forcefn,mj_contactForce); GET(jac,mj_jac);
    return 1;
}
// All compiled variants have identical named indices and topology.
struct Indices {int q[13],v[13],a[13],j[13],body[13],aq[2],av[2],aa[2],left[5],right[5],gap[25],hit[25],fz[2],sole[2],floor,torso,root,imu;};
static double gap(const mjModel* m,mjData* probe,const Indices& id) {
    kin(m,probe); double g=.011;
    for(int i:id.left)for(int j:id.right)g=std::min(g,dist(m,probe,i,j,g,nullptr));
    return g;
}
static double clip(double x,double lo,double hi) {return std::min(hi,std::max(lo,x));}
static void cross(const double* a,const double* b,double* c) {for(int i=0;i<3;i++)c[i]=a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3];}
// trace layout is defined in native.py. Wrenches are expressed in world axes at each joint.
API void advance(int N,int threads,const uintptr_t* ms,const uintptr_t* ds,const uintptr_t* ps,
 const Indices* idx,const double* home,const double* limits,const double* curve,const double* holds,
 const double* freevel,const double* legacy,const double* action,const double* par,double* memory,
 double* finalstate,double* sensed,double* features,float* trace,int width) {
    const auto& id=*idx;
#pragma omp parallel for num_threads(threads) schedule(static)
    for(int n=0;n<N;n++) {
        auto m=(const mjModel*)ms[n];auto d=(mjData*)ds[n];auto probe=(mjData*)ps[n];
        const double* p=par+n*12; double* mem=memory+n*39; double* f=features+n*113;
        std::fill(f,f+113,0.); f[80]=.011;
        double target[13],initialtarget[13],pred[64];
        // 39-column command packet. Probe is a fresh, fixed-base copy, fed by encoders only.
        const double* a=action+39*n;
        std::copy(m->qpos0,m->qpos0+m->nq,probe->qpos);
        for(int i=0;i<13;i++){
            initialtarget[i]=target[i]=clip(home[i]+a[i],limits[2*i],limits[2*i+1]);
            probe->qpos[id.q[i]]=a[13+i];
        }
        double minnow=gap(m,probe,id);
        std::copy(probe->qpos,probe->qpos+m->nq,pred);
        for(int i=0;i<13;i++)pred[id.q[i]]+=a[26+i]*.042;
        std::copy(pred,pred+m->nq,probe->qpos);
        if(std::min(minnow,gap(m,probe,id))<.010) {
            for(int k=1;k<=4;k++) {
                std::copy(initialtarget,initialtarget+13,target);
                f[92]=k;
                for(int i:{2,8})target[i]-=.02617993877991494*k;
                for(int i:{1,7})target[i]*=1-.15*k;
                std::copy(pred,pred+m->nq,probe->qpos);
                for(int i=0;i<13;i++)probe->qpos[id.q[i]]+=.45*(target[i]-a[i+13]);
                if(gap(m,probe,id)>=.010)break;
            }
            for(int i=0;i<13;i++)target[i]=clip(target[i],limits[2*i],limits[2*i+1]);
        }
        std::fill(d->xfrc_applied+6*id.torso,d->xfrc_applied+6*id.torso+6,0.);
        d->xfrc_applied[6*id.torso]=p[9]; d->xfrc_applied[6*id.torso+1]=p[10];
        d->xfrc_applied[6*id.torso+3]=-p[11]*p[10]; d->xfrc_applied[6*id.torso+4]=p[11]*p[9];
        for(int sub=0;sub<10;sub++){
            float* row=trace?trace+(n*10+sub)*width:nullptr;int off=0;
            auto write=[&](const double* x,int k){if(row){for(int i=0;i<k;i++)row[off++]=(float)x[i];}};
            double v[13],raw[13],lo[13],hi[13],tau[13],pos[13];
            double pre[21];if(row){write(d->qpos,m->nq);std::copy(d->qvel,d->qvel+21,pre);}
            for(int i=0;i<13;i++){
                pos[i]=d->qpos[id.q[i]];v[i]=d->qvel[id.v[i]];
                double err=(sub<p[6]?mem[i]:target[i])-pos[i];
                err=std::copysign(std::max(0.,std::abs(err)-p[5]/2),err);
                raw[i]=p[0]*(mem[13+i]*err<0?12.:4.)*err-.162*p[1]*v[i];
                double hold=holds[i]*p[2]*p[8],end=freevel[i]*p[3]*p[8],brake=hold*p[4],cap;
                if(p[7]>0){
                    hold=legacy[3*i]*p[2];end=5.97*p[3];brake=legacy[3*i+1]*p[2]*p[4];
                    cap=hold+clip((std::abs(v[i])-2*p[3])/(end-2*p[3]),0.,1.)*(legacy[3*i+2]*p[2]-hold);
                }else{
                    double u=std::min(std::abs(v[i])/(p[3]*p[8])*100.,1199.);int j=(int)u;
                    const double* g=curve+i*1201;cap=(g[j]+(u-j)*(g[j+1]-g[j]))*p[2]*p[8];
                }
                lo[i]=v[i]>0?-brake:-cap;hi[i]=v[i]>0?cap:brake;
                if(std::abs(v[i])<.229*3.141592653589793/30){lo[i]=-hold;hi[i]=hold;}
                if(std::abs(v[i])>end&&raw[i]*v[i]>0)lo[i]=hi[i]=-std::copysign(brake,v[i]);
                d->ctrl[id.a[i]]=tau[i]=clip(raw[i],lo[i],hi[i]);
                f[i]+=raw[i]*raw[i]/10.;f[13+i]+=std::abs(raw[i]-tau[i])>1e-5?.1:0.;
                f[26+i]+=std::abs(tau[i]*v[i])*.002; f[39+i]=raw[i];f[52+i]=tau[i];f[65+i]=v[i];
            }
            for(int i=0;i<2;i++)d->ctrl[id.aa[i]]=clip(-.15*d->qpos[id.aq[i]]-.022*d->qvel[id.av[i]],-.025,.025);
            std::fill(d->qacc_warmstart,d->qacc_warmstart+m->nv,0.);stepfn(m,d);
            for(int i=0;i<13;i++){mem[13+i]=(d->qvel[id.v[i]]-v[i])/.002;mem[26+i]=tau[i];}
            double grfs[2]={std::abs(d->sensordata[id.fz[0]]),std::abs(d->sensordata[id.fz[1]])};
            const double weight=m->body_subtreemass[id.root]*9.81;
            f[93+2*sub]=grfs[0];f[94+2*sub]=grfs[1];
            f[85]+=.1*(std::min(grfs[0],grfs[1])>=.05*weight);
            f[86]+=.1*std::min(.25,std::min(grfs[0],grfs[1])/weight);
            const int joints[4]={2,8,4,10};
            for(int k=0;k<4;k++){int i=joints[k];f[87+k]+=.1*std::abs(raw[i]-tau[i])/std::max(.1,holds[i]);}
            f[91]+=.1*(std::max(grfs[0],grfs[1])<=0.);
            f[78]=std::max(f[78],grfs[0]);f[79]=std::max(f[79],grfs[1]);
            double g=.011,hit=0.;for(int i=0;i<25;i++){g=std::min(g,d->sensordata[id.gap[i]]);const double* h=d->sensordata+id.hit[i]+1;hit+=std::sqrt(h[0]*h[0]+h[1]*h[1]+h[2]*h[2]);}
            f[80]=std::min(f[80],g);f[81]=std::max(f[81],hit);
            const double* com=d->subtree_com;std::copy(com,com+3,f+82);
            if(row){
                write(pos,13);write(v,13);write(raw,13);write(tau,13);write(lo,13);write(hi,13);write(target,13);
                write(com,3);write(d->site_xmat+9*id.imu,9);write(grfs,2);write(&g,1);write(&hit,1);
                write(d->sensordata,m->nsensordata);
                rne(m,d);double rootcom[3];std::copy(d->subtree_com+3*id.root,d->subtree_com+3*id.root+3,rootcom);
                for(int i=0;i<13;i++){const double* w=d->cfrc_int+6*id.body[i];const double* anchor=d->xanchor+3*id.j[i];
                    double arm[3],moment[3];for(int j=0;j<3;j++)arm[j]=rootcom[j]-anchor[j];cross(arm,w+3,moment);for(int j=0;j<3;j++)moment[j]+=w[j];
                    write(w+3,3);write(moment,3);write(anchor,3);write(d->xaxis+3*id.j[i],3);}
                double slip[2]={},loads[2]={},maxerr=0.;
                for(int i=0;i<13;i++)maxerr=std::max(maxerr,std::abs(tau[i]-d->qfrc_actuator[id.v[i]]));
                for(int j=0;j<d->ncon;j++){const auto& c=d->contact[j];if(c.efc_address<0)continue;
                    for(int s=0;s<2;s++)if((c.geom[0]==id.floor&&c.geom[1]==id.sole[s])||(c.geom[1]==id.floor&&c.geom[0]==id.sole[s])){
                        double fw[6],jp[192];forcefn(m,d,j,fw);jac(m,d,jp,nullptr,c.pos,m->geom_bodyid[id.sole[s]]);
                        double vx=0,vy=0;for(int k=0;k<m->nv;k++){vx+=jp[k]*d->qvel[k];vy+=jp[m->nv+k]*d->qvel[k];}
                        double load=std::abs(c.frame[2]*fw[0]+c.frame[5]*fw[1]+c.frame[8]*fw[2]);
                        loads[s]+=load;slip[s]+=load*std::hypot(vx,vy);}}
                for(int i=0;i<2;i++)slip[i]/=std::max(1e-9,loads[i]);write(slip,2);write(&maxerr,1);
                write(pre,21);write(d->qacc,21);write(d->qfrc_actuator,21);
                // RNE at the head and shoulder anchors, then all active contact wrenches on geom 1.
                for(int b:{3,4,5}){
                  auto A=d->xpos+3*b;auto W=d->cfrc_int+6*b;double arm[3],mom[3];
                  for(int k=0;k<3;k++)arm[k]=rootcom[k]-A[k];cross(arm,W+3,mom);
                  for(int k=0;k<3;k++)mom[k]+=W[k];
                  write(W+3,3);write(mom,3);write(A,3);
                }
                double buf[16][11]={},count=0.;
                for(int j=0;j<d->ncon;j++){
                  const auto &ct=d->contact[j];if(ct.efc_address<0)continue;
                  int index=(int)count;count++;if(index>=16)continue;
                  double cf[6];forcefn(m,d,j,cf);double *v=buf[index];
                  v[0]=ct.geom[0];v[1]=ct.geom[1];
                  for(int k=0;k<3;k++){
                    v[2+k]=ct.pos[k];
                    for(int h=0;h<3;h++){v[5+k]+=ct.frame[3*h+k]*cf[h];v[8+k]+=ct.frame[3*h+k]*cf[3+h];}
                  }
                }
                write(&count,1);write(buf[0],176);write(d->cfrc_int+6*id.root,6);
            }
        }
        std::copy(target,target+13,mem);
        double* st=finalstate+n*(1+m->nq+m->nv);st[0]=d->time;std::copy(d->qpos,d->qpos+m->nq,st+1);std::copy(d->qvel,d->qvel+m->nv,st+1+m->nq);
        std::copy(d->sensordata,d->sensordata+m->nsensordata,sensed+n*m->nsensordata);
    }
}
