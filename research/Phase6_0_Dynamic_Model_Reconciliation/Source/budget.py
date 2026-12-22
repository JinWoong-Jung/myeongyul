from study import *
def run():
 for name,tags,v,seeds in [
  ('budget',['M3','S_loom5','S_loom10','S_loom20','S_bearing'],.35,settings['test_seeds']),
  ('budget2',['M3','S_loom5','S_loom10','S_loom20','S_bearing'],.35,[62011,62027,62039,62057,62071]),
  ('asymmetry',['M3','S_shift2','S_shiftR2','S_asym5','S_shiftR5','S_asym10','S_asymR10','S_asym20','S_shiftR20'],.35,settings['test_seeds']),
  ('pair40',['M3','S_loom5','S_loom10','S_loom20','S_bearing','M5_pair','M5_access'],.40,settings['test_seeds'])]:
  f=L/('extra_'+name+'.csv')
  if not f.exists():write(f,batch(name,tags,'cycle',v,seeds))
if __name__=='__main__':run()
