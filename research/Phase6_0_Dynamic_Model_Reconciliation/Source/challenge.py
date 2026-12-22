"""Supplemental comparisons with an explicit control and fixed 6A seeds."""
from study import *
class Fixed(Study):
 def engine(self,*args):
  e=super().engine(*args)
  body=Body(load(F/'M3.json'))
  self.st.body.w[:]=body.w;self.st.body.com[:]=body.com
  return e
def main():
 first=settings['test_seeds'];later=[62011,62027,62039,62057,62071]
 tests=[('wiring',['M3','M5_pair','M5_access','S_wire'],.35,later,'nominal',Study),
        ('critical',['M3','S_torsoUp','S_thighUp','S_shankUp','S_footUp','S_headUp','S_ankleUp','S_wire'],.40,first,'nominal',Study),
        ('fixed',['M3','M4_light','M4_dense','M4_legLight','M4_heavyTop','M5_pair','M5_access'],.35,first,'nominal',Fixed),
        ('critical2',['M3','S_torsoUp','S_thighUp','S_shankUp','S_footUp','S_headUp','S_ankleUp','S_wire'],.35,later,'nominal',Study)]
 for mode in ['delay','friction','zero']:
  tests.append(('stress_'+mode,['N2_W','M2','M3'],.35,first,mode,Study))
 for sec,tags,v,seeds,profile,driver in tests:
  dest=L/('extra_'+sec+'.csv')
  if dest.exists():continue
  out=batch(sec,tags,'cycle',v,seeds,stress=profile,driver=driver)
  for row in out:row['fk_parameters']='M3' if driver is Fixed else row['model']
  write(dest,out)
if __name__=='__main__':main()
