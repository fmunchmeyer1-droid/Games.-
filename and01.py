from android40 import PAGES, Controller, page_data, paginate

def columns(width): return max(2,min(6,int(width)//100))
def pages(): return tuple(dict.fromkeys(('Stadt','Räume','Slots',*PAGES)))
