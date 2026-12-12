import xbmcgui
import scheduler as s
if __name__=='__main__':
    d=xbmcgui.Dialog()
    try:
        i=d.select(s.TITLE,['Inspect automatic refresh','Enable automatic Cricky refresh','Disable automatic refresh','Inventory active profile discovery rows (read only)'])
        if i==0:d.textviewer(s.TITLE,s.report())
        elif i in (1,2):s.toggle(i==1);d.textviewer(s.TITLE,s.report())
        elif i==3:d.textviewer(s.TITLE,s.inventory())
    except Exception:d.ok(s.TITLE,'HOLD: prerequisite, profile or local storage check failed. No skin changes.')
