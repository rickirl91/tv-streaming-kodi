"""One-shot parent-reviewed cloud catalogue import; no playback or settings.

Reuses the existing exact recovery validator and private checkpoint journal.
Never imports partial assessment coverage or cloud parental decisions; the
local policy and display metadata must be unchanged throughout the preview.
"""
from dataclasses import dataclass
import hashlib
import time
from typing import Optional

import catalogue as cat
import core as c
import stability as st
import synopses
import ross_media_sync as sync
from ross_media_cloud import Reader, CloudError, need, compact


@dataclass(frozen=True)
class Proposal:
    local_digest: str
    synopsis_digest: Optional[str]
    version: str
    revision: int
    candidate_digest: str
    report: tuple


def candidate_digest(candidate):
    # generated_at/updated may legitimately advance between two HTTP reads
    # of the same evidence. The manifest digest covers the assessment clock,
    # identities, catalogue data and parent decisions independently.
    state={k:v for k,v in candidate.items() if k!='updated'}
    return hashlib.sha256(compact(state)).hexdigest()


def read_local(root,guard):
    guard()
    need(st.inspect(root)[0] is None,'Interrupted transaction requires parent review')
    need(c.read(root,c.POLICY) is None,'Conflicting child policy')
    raw=c.read(root,c.SNAP)
    need(raw is not None,'Existing Ross catalogue required')
    local=cat.validate_snapshot(c.load(raw))
    need(local['version']==4,'Existing Ross v4 catalogue required')
    descriptions,description_raw=synopses.checked_cache(root)
    return raw,local,descriptions,description_raw


def unchanged(root,raw,description_raw,guard):
    guard()
    need(c.read(root,c.POLICY) is None,'Conflicting child policy')
    need(st.inspect(root)[0] is None,'Interrupted transaction requires parent review')
    need(c.read(root,c.SNAP)==raw and
         c._read(root,synopses.REL,limit=16_000_000)==description_raw,
         'Local catalogue or synopsis cache changed; preview again')


def preview(root,reader,guard,clock=time.time):
    raw,local,descriptions,description_raw=read_local(root,guard)
    manifest,headers=reader.sync_preview()
    unchanged(root,raw,description_raw,guard)
    report,candidate=sync.plan(local,manifest,descriptions,int(clock()),headers)
    if candidate is None:return report,None
    proposal=Proposal(c.tx.digest(raw),c.tx.digest(description_raw),
                      manifest['version'],manifest['revision'],candidate_digest(candidate),
                      tuple(sorted(report.items())))
    return report,proposal


def apply(root,reader,guard,proposal,clock=time.time):
    """Apply only the exact, still-current parent-reviewed full manifest.

    Call only after explicit parent confirmation. Credentials never enter the
    snapshot or checkpoint. One file changes: the Ross catalogue. Existing
    rollback and interrupted-write recovery remain available.
    """
    need(type(proposal) is Proposal,'Parent-reviewed cloud proposal required')
    raw,local,descriptions,description_raw=read_local(root,guard)
    need(c.tx.digest(raw)==proposal.local_digest and
         c.tx.digest(description_raw)==proposal.synopsis_digest,
         'Local catalogue or synopsis cache changed; preview again')
    manifest,headers=reader.sync_preview()
    unchanged(root,raw,description_raw,guard)
    report,candidate=sync.plan(local,manifest,descriptions,int(clock()),headers)
    need(candidate is not None and manifest['version']==proposal.version and
         manifest['revision']==proposal.revision and
         candidate_digest(candidate)==proposal.candidate_digest and
         tuple(sorted(report.items()))==proposal.report,
         'Cloud evidence changed or no longer ready; preview again')
    # The proposal planner must preserve the complete existing parental state,
    # favourites and regions. Exact list equality avoids silent reordering or
    # dropping local approvals. Pending assessed keys alone may be removed.
    need(all(candidate[k]==local[k] for k in ('approved','blocked','favourites','regions','page')),
         'Unexpected local policy or preferences change')
    need(candidate['pending']==[k for k in local['pending'] if k not in candidate['checked']],
         'Unexpected local pending change')
    need(set(local['checked'])<=set(candidate['checked']) and
         all(candidate['checked'][k]>=v for k,v in local['checked'].items()),
         'Cloud assessment coverage changed')
    if all(candidate[k]==local[k] for k in candidate if k!='updated'):
        return {'changed':False,'backup_verified':False}
    data=compact(candidate)
    need(len(data)<=16_000_000,'Cloud catalogue exceeds local file limit')
    cat.validate_snapshot(candidate)
    def commit_guard():
        guard()
        need(c.read(root,c.POLICY) is None and
             c._read(root,synopses.REL,limit=16_000_000)==description_raw,
             'Local policy or synopsis cache changed')
        need(int(clock())<manifest['expires_at'],'Cloud manifest expired; preview again')
    # Existing setup transaction: verify checkpoint bytes before mutation,
    # mark in-flight, compare old digest, atomically replace, read back and
    # clear the marker only after complete verification.
    commit_guard()
    checkpoint=c.apply_ross(root,{c.SNAP:data},commit_guard,{c.SNAP:proposal.local_digest},
                           lambda cp:st.checkpoint_marker(root,commit_guard,cp))
    need(checkpoint is not None,'Catalogue checkpoint unavailable')
    need(c.read_snapshot(root)==candidate,'Catalogue read-back failed; parent review required')
    st.resolve(root,commit_guard,expected_state='complete')
    return {'changed':True,'backup_verified':True}


def parent_adopt(root,guard,dialog,gui,cancel=lambda:False):
    def checked():
        guard()
        need(not cancel(),'Cloud import cancelled; previous catalogue retained or checkpoint available')
    checked()
    origin=dialog.input('Verified Ross content Worker HTTPS origin').strip()
    if not origin:return
    checked()
    token=dialog.input('Dedicated Ross media reader token',type=gui.INPUT_ALPHANUM,option=gui.ALPHANUM_HIDE_INPUT)
    if not token:return
    try:
        reader=Reader(origin,token)
        token=None
        report,proposal=preview(root,reader,checked)
        lines=[k.replace('_',' ').capitalize()+': '+str(v) for k,v in report.items()]
        if proposal is None:
            checked();dialog.textviewer('Ross cloud import held','\n'.join(lines)+'\n\nNo catalogue or permissions changed.')
            return
        checked()
        dialog.textviewer('Ross cloud import preview','\n'.join(lines)+'\n\nNo changes made.')
        checked()
        if not dialog.yesno('Import reviewed Ross catalogue?',
                'Replace only the Ross catalogue with this complete assessment? Existing parental decisions, favourites, layouts, credentials and playback restrictions stay unchanged. A private rollback checkpoint is verified before replacement.'):
            return
        result=apply(root,reader,checked,proposal)
        checked()
        dialog.ok('Ross cloud catalogue',
                  'Catalogue imported and rollback checkpoint verified. Restart Kodi before entering Ross.' if result['changed']
                  else 'Catalogue already current. No files changed.')
    except CloudError as exc:
        # Fixed CloudError status only. Do not expose credentials, paths or
        # raw Cloudflare/OS exception bodies.
        guard();dialog.ok('Ross cloud import held',str(exc))
    except Exception:
        # Recovery validator, I/O and transport errors must not leak paths or
        # upstream exception details. The checkpoint journal is left intact.
        guard();dialog.ok('Ross cloud import held','Import could not complete. Check the existing recovery tool before retrying.')
    finally:token=None
