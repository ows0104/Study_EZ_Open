"""Evidence never silently substitutes another source or an arbitrary first page."""
from types import SimpleNamespace
from copy import deepcopy
from unittest.mock import patch
from tests.root_support import setup,document
client,user,SessionLocal=setup()
from app.root_learning.evidence import attach_evidence
doc=document();doc['review']['sources'][0].update(page_count=5,label='original.pdf')
row=SimpleNamespace(document=doc,subject='test',run_id='demo')
source={'id':'S1','sha256':doc['review']['sources'][0]['sha256'],'filename':'original.pdf',
        'snapshotKey':'frozen/original.pdf','pageCount':5,'contentType':'application/pdf'}
generation=SimpleNamespace(web_dispatch=None,packet={'sources':[source]})
question={'question_id':'Q1','source_refs':[{'source_id':'S1','locator':'p2-3'},{'source_id':'S1','locator':'p99'},
    {'source_id':'EXT','locator':'p1'}]}
before=deepcopy(doc)
with patch('app.root_learning.evidence.ObjectStorage')as storage:
    storage.return_value.presign_download.return_value='https://example.invalid/signed.pdf?token=synthetic'
    out={};attach_evidence(None,row,question,generation,out)
    assert [s['page']for s in out['pdfSlides']]==[2,3]
    assert all(s['sourceSha256']==source['sha256']for s in out['pdfSlides'])
    assert all(s['proxyPath']==f"/api/root-learning/lectures/test/demo/sources/S1?sha={source['sha256']}"for s in out['pdfSlides'])
    assert out['sourceLinks'][0]['label']=='original.pdf'
    assert storage.return_value.presign_download.call_args.kwargs['inline']
    no_page={};attach_evidence(None,row,{'source_refs':[]},generation,no_page)
    assert no_page['pdfSlides']==[]
    changed=SimpleNamespace(web_dispatch=None,packet={'sources':[{**source,'sha256':'0'*64}]})
    mismatch={};attach_evidence(None,row,question,changed,mismatch)
    assert mismatch['pdfSlides']==[] and mismatch['sourceLinks']==[]
    unrelated={};attach_evidence(None,row,question,None,unrelated)
    assert unrelated=={}
assert row.document==before
print('PASS: exact source hash and bounded cited pages, inline PDF, no invented page, no mutation')

# 족집게형 강의(marked-links/1, docs/changes/2026-12-22-marked-page-links): 교수가 짚은 쪽 슬라이드에만 표시가 붙는다.
recorded=SimpleNamespace(id='g1',result_digest='d1',web_dispatch=None,packet={'sources':[source]})
with patch('app.root_learning.evidence.ObjectStorage')as storage,\
     patch('app.root_learning.review_notes.for_generation',return_value={'notes':[],'issues':[],'markedPages':[3]}):
    storage.return_value.presign_download.return_value='https://example.invalid/signed.pdf?token=synthetic'
    out={};attach_evidence(None,row,question,recorded,out)
    assert [(s['page'],s.get('marked'))for s in out['pdfSlides']]==[(2,None),(3,True)]
from app.root_learning.review_notes import marked_pages
assert marked_pages({'manifest':{'v6':{'marked':{'pages':[{'source_id':'S1','pages':[15,8]},{'source_id':'S2','pages':[1]}]}}}})==[8,15]
assert marked_pages({'manifest':{'v6':{'marked':None}}})==[] and marked_pages({'manifest':{}})==[]
print('PASS: only the professor-marked notes pages carry the marked flag')
