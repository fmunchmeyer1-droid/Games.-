import math
PALETTE={'residential':(.30,.58,.48),'shop':(.72,.49,.25),'laboratory':(.35,.48,.75)}
def color(kind): return PALETTE.get(kind,(.32,.42,.55))
def light(minute): return .55+.45*max(0,math.sin(math.pi*((minute%1440)-360)/720)) if 360<=minute%1440<=1080 else .55
def sprite(t): return math.sin(t*6)*.08
