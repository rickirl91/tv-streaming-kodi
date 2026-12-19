"""Parent-only Ria catalogue and initial saved layout. No other profiles modified."""
import catalogue as cat,layout,artwork,reviewed_images

def main():
    import xbmc,xbmcgui
    from context import parent,ross_art_root
    d=xbmcgui.Dialog();title='PETFLIX Ria'
    try:
        root,master,guard=parent()
        current=layout.read(layout.target(root,layout.POLICY),cat.LIMIT)
        previous=cat.decode(current) if current is not None else cat.selected(cat.DEFAULT)
        c=d.select(title,['Prepare Ria Home (initial setup)','View catalogue and setup status','Restore original layout (exact checkpoint only)','Update visible shows / artwork','Restore previous show selection'])
        if c<0:return
        if c==1:
            posters,heroes=reviewed_images.coverage(previous)
            d.textviewer(title,'\n'.join([cat.SHOWS[k][0] for k in previous['visible']])+f'\n\nSaved catalogue: {"present" if current else "not staged"}\nPoster references: {posters} / {len(previous["visible"])}\nHero references: {heroes} / {len(previous["visible"])}\nIncludes fixed public artwork fallbacks. Actual image delivery depends on the source.\nPlayback disabled. No viewing history or permissions inherited. Artwork from TMDb and reviewed public show-image links.')
            return
        if c==2:
            if d.yesno(title,'Restore the original Ria layout, only if the checkpoint still matches?'):
                layout.restore(root,guard);d.ok(title,'Ria rollback verified. Restart Kodi.')
            return
        if c==4:
            if d.yesno(title,'Restore the previous Ria show selection?'):
                layout.restore_selection(root,guard);d.ok(title,'Selection restored. Restart Kodi.')
            return
        if c not in (0,3):return
        if c==0 and layout.checkpoint_path(root).exists():raise ValueError('Initial layout checkpoint already exists; use Update visible shows / artwork.')
        if c==3 and current is None:raise ValueError('Prepare Ria Home first.')

        keys=list(cat.SHOWS)
        chosen=d.multiselect('Choose shows to DISPLAY (not playback approval)',[cat.SHOWS[k][0] for k in keys],preselect=[keys.index(k) for k in previous['visible']])
        if chosen is None:return
        selected=[keys[i] for i in chosen]
        if not selected:d.ok(title,'Select at least one show to stage.');return
        guard()
        art={k:v for k,v in previous['art'].items() if k in selected}
        hero={k:v for k,v in previous.get('hero',{}).items() if k in selected}
        status='Artwork lookup skipped'
        # Public TMDb art paths only; no policy, history or credentials imported.
        if d.yesno(title,'Find posters and wide hero images using existing public metadata and the local parent TMDb key? No viewing activity or playback permissions are copied.'):
            p=xbmcgui.DialogProgress();p.create(title,'Finding show artwork...')
            try:
                monitor=xbmc.Monitor()
                try:ross_root=ross_art_root(master)
                except Exception:ross_root=None
                art,hero,status=artwork.collect(master,selected,art,guard,lambda:p.iscanceled() or monitor.abortRequested(),lambda i,n:p.update(int(i*100/max(1,n)),'Finding show artwork...'),ross_root,hero)
                if p.iscanceled() or monitor.abortRequested():return
            finally:p.close()
        data=cat.selected(selected,art,hero)
        posters,heroes=reviewed_images.coverage(data)
        artwork_report=f'{status}. Poster references: {posters}/{len(selected)}. Hero references: {heroes}/{len(selected)} (including reviewed public links). Image delivery is not verified here.'
        guard()
        if c==3:
            if d.yesno(title,'Update only Ria show visibility and artwork metadata? No playback permissions are granted.'):
                layout.update_policy(root,current,data,guard);d.ok(title,'Ria selection saved. Restart Kodi to refresh Home widgets. '+artwork_report)
            return
        old,new=layout.plan(root,data,layout.stamp())
        if not d.yesno(title,f'Stage {len(selected)} shows in Ria only? Replace saved Home widgets and hub shortcuts, retaining a private rollback checkpoint. Power menu, profile PINs, Ross and adult files unchanged. No playback. Keep supervised.'):return
        if layout.apply(root,old,new,guard):
            d.ok(title,'Ria Home staged. Enable PETFLIX Ria in Ria only, fully quit and reopen Kodi, then inspect Home and verify switching. Playback remains disabled. '+artwork_report)
        else:d.ok(title,'No changes required.')
    except ValueError as e:d.ok(title,str(e) if type(e) is ValueError else 'Local setup data unavailable.')
    except Exception:d.ok(title,'Setup could not be verified. No additional actions requested; checkpoint retained if created.')
if __name__=='__main__':main()
