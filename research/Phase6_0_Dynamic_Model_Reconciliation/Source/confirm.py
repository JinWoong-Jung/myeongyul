"""Complete full 8-seed matched harness and high-speed oracle comparisons."""
from study import *
def confirm():
 for name,tags,speed,scen,method in [
  ('D40',['M3','M5_pair','M5_access','S_wire'],.4,'cycle','F3'),
  ('D40s',['M3','M5_pair','M5_access'],.4,'std','F3'),
  ('D35s',['M3','M5_pair','M5_access'],.35,'std','F3'),
  ('oracle40',['N2_X','N2_W','M2','M3'],.4,'cycle','A_x'),
  ('oracle40s',['N2_X','N2_W','M2','M3'],.4,'std','A_x')]:
  dest=L/('extra_'+name+'.csv')
  if not dest.exists():write(dest,batch(name,tags,scen,speed,[62011,62027,62039,62057,62071],method))
if __name__=='__main__':confirm()
