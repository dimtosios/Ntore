"""One MLX thread. Drop obsolete work at queue boundaries and between tokens."""
import queue,threading,itertools,select,socket,time
from concurrent.futures import Future
from collections import OrderedDict

def disconnected(conn):
    if conn is None:return False
    try:
        if select.select([conn],[],[],0)[0]:
            return not conn.recv(1,socket.MSG_PEEK)
    except (OSError,ValueError):return True
    return False

class Scheduler:
    def __init__(self):
        self.jobs=queue.PriorityQueue()
        self.counter=itertools.count()
        self.guard=threading.Lock()
        self.trace=OrderedDict()
        self.audio=0
        self.pending=0
        threading.Thread(target=self.worker,daemon=True).start()

    def state(self,sid):
        if sid not in self.trace:
            if len(self.trace)>128:self.trace.popitem(last=False)
            self.trace[sid]=dict(closed=False,final=-1,revision=-1)
        return self.trace[sid]

    def cancel(self,sid,close=False):
        with self.guard:
            data=self.state(sid)
            data['cancel']=data.get('cancel',0)+1
            if close:data['closed']=True

    def submit(self,kind,fn,sid='',serial=0,conn=None):
        future=Future()
        with self.guard:
            data=self.state(sid)
            speech=kind in ('final','preview')
            if speech:
                self.audio+=1
                self.pending+=1
                if kind=='final':data['final']=max(data['final'],serial)
            if kind=='coach':data['revision']=max(data['revision'],serial)
            generation=self.audio
            cancel=data.get('cancel',0)
        deadline=time.monotonic()+({'preview':6,'coach':10,'final':25}.get(kind,600))
        def stale():
            if kind=='load':return False
            if data['closed'] or time.monotonic()>deadline or disconnected(conn):return True
            if kind=='preview':return serial<=data['final']
            if kind=='coach':return data.get('cancel',0)!=cancel or self.pending>0 or self.audio!=generation or serial<data['revision']
            return False
        rank={'final':0,'preview':1,'load':2,'coach':3}[kind]
        self.jobs.put((rank,next(self.counter),future,fn,stale,speech))
        return future

    def worker(self):
        while True:
            _,_,f,fn,stop,speech=self.jobs.get()
            try:
                value='' if stop() else fn(stop)
                f.set_result('' if stop() else value)
            except Exception as exc:f.set_exception(exc)
            finally:
                if speech:
                    with self.guard:self.pending-=1
                self.jobs.task_done()
