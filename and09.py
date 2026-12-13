from time import monotonic
class Cache:
 def __init__(self,ttl=.25,clock=monotonic):self.ttl=ttl;self.clock=clock;self.data={}
 def get(self,key,load):
  now=self.clock(); old=self.data.get(key)
  if old is None or now-old[0]>=self.ttl:self.data[key]=(now,load())
  return self.data[key][1]
 def invalidate(self):self.data.clear()
