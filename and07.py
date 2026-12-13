def hud(c):
 h=c.hud(); return {**h,'clock':f"{h['minute']//60%24:02d}:{h['minute']%60:02d}",'day':h['minute']//1440+1}
QUICK=(('Essen','consume food'),('Trinken','consume water'),('1h','tick 1'))
