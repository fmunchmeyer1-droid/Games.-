import math
from visual import snapshot

def vector(x,y,dead=.18):
 m=math.hypot(x,y)
 if m<dead:return (0.,0.)
 return x/max(1,m),y/max(1,m)
def move(c,x,y):
 x,y=vector(x,y)
 return bool((x or y) and c.direction(x,y))
