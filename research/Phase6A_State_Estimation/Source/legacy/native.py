from runtime import *
class Engine(Base):
    def reset(self,rows,selection,jitter=None):
        for pos,(row,mi) in enumerate(zip(rows,selection)):
            mi=int(mi);m=self.models[mi];d=self.datas[row];src=self.starts[mi]
            self.select[row]=mi;self._ms[row]=m._address
            mj.mj_resetData(m,d);d.qpos[:]=src.qpos
            if jitter is not None:d.qpos[self.layout.qpos]+=jitter[pos]
            mj.mj_forward(m,d);self.sensor[row]=d.sensordata;self.states[row]=np.r_[0.,d.qpos,d.qvel]
            self.mem[row]=0.;self.mem[row,:13]=self.home;self.f[row]=0.;self.f[row,82:85]=d.subtree_com[0]
    def read(self):
        return observe(self)
    def advance(self,actions,trace=False):
        actions=np.ascontiguousarray(actions,np.float64)
        arr=np.empty((self.n,10,self.width),np.float32) if trace else None
        arrays=(self._ms,self._ds,self._ps,self.idx,self.home,self.lim,self.grid,self.hold,self.free,self.legacy,
                actions,self.par,self.mem,self.states,self.sensor,self.f,arr)
        self.fn(self.n,self.threads,*[a.ctypes.data if a is not None else None for a in arrays],self.width)
        return arr
    def unpack(self,x):
        sizes={"qpos":self.m.nq,"q":13,"dq":13,"raw":13,"applied":13,"lower":13,"upper":13,"target":13,"com":3,"rot":9,
               "grf":2,"gap":1,"hit":1,"sensor":self.m.nsensordata,"joint_wrench_anchor_axis":156,"slip":2,"transmission_error":1}
        out={};start=0
        for key,num in sizes.items():
            out[key]=x[...,start:start+num];start+=num
        assert start==x.shape[-1];return out

