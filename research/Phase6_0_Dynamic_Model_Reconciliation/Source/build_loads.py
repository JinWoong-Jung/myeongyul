"""Create a second logging-only native engine from the unchanged 6A kernel."""
from pathlib import Path
import subprocess
d=Path(__file__).resolve().parent
p=d/'legacy'
s=(p/'sensor_plant.cpp').read_text()
def patch(old,new):
 global s
 assert s.count(old)==1
 s=s.replace(old,new)
patch('if(row)write(d->qpos,m->nq);','''double pre[21];if(row){write(d->qpos,m->nq);std::copy(d->qvel,d->qvel+21,pre);}''')
patch('write(&maxerr,1);','''write(&maxerr,1);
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
                write(&count,1);write(buf[0],176);write(d->cfrc_int+6*id.root,6);''')
(p/'loads.cpp').write_text(s)
(d/'build_extra.cmd').write_text((d/'build_sensor.cmd').read_text().replace('sensor_plant','loads'))
subprocess.run([str(d/'build_extra.cmd')],check=True,cwd=d)
