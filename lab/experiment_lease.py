"""Process-held Windows byte lock, released by the OS if a driver crashes."""
import functools,os,threading
from pathlib import Path
from .pilot import ROOT

class HardwareLease:
 def __init__(self,path=None):self.path=Path(path or ROOT/'results/.hardware-experiment.lock');self.file=None;self.owner=None
 def __enter__(self):
  self.path.parent.mkdir(parents=True,exist_ok=True);self.file=self.path.open('a+b');self.file.seek(0,2)
  if self.file.tell()==0:self.file.write(b'0');self.file.flush()
  self.file.seek(0)
  try:
   if os.name=='nt':
    import msvcrt
    msvcrt.locking(self.file.fileno(),msvcrt.LK_NBLCK,1)
   else:
    import fcntl
    fcntl.flock(self.file.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
  except OSError:
   self.file.close();self.file=None;raise RuntimeError('Another hardware experiment is already active')
  self.owner=threading.get_ident();return self
 def __exit__(self,*_):
  if self.file:
   self.file.seek(0)
   if os.name=='nt':
    import msvcrt
    msvcrt.locking(self.file.fileno(),msvcrt.LK_UNLCK,1)
   else:
    import fcntl
    fcntl.flock(self.file.fileno(),fcntl.LOCK_UN)
   self.file.close();self.file=None;self.owner=None
 @classmethod
 def busy(cls,path=None):
  try:
   with cls(path):return False
  except RuntimeError:return True

def exclusive_run(function):
 @functools.wraps(function)
 def wrapped(self,*args,**kwargs):
  lease=getattr(self,'_suite_lease',None)
  if lease is not None:
   if lease.owner!=threading.get_ident():raise RuntimeError('Another suite owns this driver')
   return function(self,*args,**kwargs)
  with HardwareLease():return function(self,*args,**kwargs)
 return wrapped

def exclusive_suite(function):
 @functools.wraps(function)
 def wrapped(demo,*args,**kwargs):
  with HardwareLease() as lease:
   demo._suite_lease=lease
   try:return function(demo,*args,**kwargs)
   finally:demo._suite_lease=None
 return wrapped
