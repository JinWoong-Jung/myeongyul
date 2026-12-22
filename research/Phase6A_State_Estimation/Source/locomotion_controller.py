"""Lateral feedback, common command shaper and legacy residual action. No hardware output."""
from pathlib import Path
import sys
import numpy as np
class Feedback:
    def __init__(self,methods):
        self.methods=np.array(methods)
        n=len(methods)
        self.prev=np.zeros(n)
        self.window=np.zeros((33,n))
        self.rel=np.zeros(n)
        self.long=np.zeros(n)
        self.finite=np.zeros((250,n))
    def update(self,t,state):
        x=state['x']
        inc=x-self.prev
        self.prev=x.copy()
        # A finite 33-tick stride estimate uses a ring of contact-relative increments.
        self.window[t%len(self.window)]=inc
        lateral=self.window.sum(0)
        self.rel=.992*self.rel+inc
        f=.65*self.rel+.56*lateral
        self.long=.997*self.long+inc
        self.finite[t%250]=inc
        recent=self.finite.sum(0)
        return np.select([np.isin(self.methods,['B','B2']),np.isin(self.methods,['F','FK']),self.methods=='short',
                          self.methods=='F2',self.methods=='F3',self.methods=='F4',self.methods=='F5'],
                         [0.,f,1.3*lateral,1.6*self.long,2.3*self.long,1.9*recent,1.45*self.long+.36*lateral],x)
