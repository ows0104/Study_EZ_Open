"""Native file transport with real owned files and synthetic provider completions."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest
import jsonschema
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'contracts'))
import generation_v2_fixture as f
from quizbank import connection_generate as g,connection_generate_v2 as producer
from runner import root_native_json as n,connection_generation as worker


def provider(out,calls=None,mutate=None):
    def run(prompt,**kwargs):
        work=kwargs['cwd'];stage=work.parent.name;ctx=n.read(Path(out)/(stage+'.input.json'))
        assert kwargs['blind']is False and kwargs['schema']==n.RECEIPT and 'Read task.md'in prompt
        assert n.read(work/'input.json')==n.clean(ctx)and n.read(work/'acceptance.schema.json')==n.schema_for(stage,ctx)
        if calls is not None:calls.append(stage)
        value,_=f.model(stage,ctx,work/'material',kwargs['model'])
        if ctx.get('initialBriefErrors'):
            value['brief']['prerequisites']=[];value['brief']['provenance']['independent_points']='derived';value['map_change_reason']='Remove invalid synthetic prerequisite, preserving original points and scope'
        path=work/'result.json';path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
        receipt={'path':'result.json','sha256':n.sha(path)}
        result={'text':json.dumps(receipt),'turns':1,'session_id':'synthetic-native','usage':{'input_tokens':100,'output_tokens':20,'cache_read_input_tokens':10,'cache_creation_input_tokens':0},
            'models':{kwargs['model']:20},'cost_usd':None,'duration_ms':5}
        if mutate:mutate(work,result,receipt)
        return result
    return run


def setup(tmp_path):
    out=tmp_path/'out';out.mkdir();packet=f.packet(tmp_path/'source.txt');sources=g.prepare(packet,out/'material')
    ctx={'brief':f.brief(sources),'initialBriefErrors':[],'_pipeline_version':'root-generation/2'}
    g.write(out/'generate.input.json',ctx);return out,packet,ctx


def test_file_transport_preserves_real_source_review_and_budget(tmp_path,monkeypatch):
    packet=f.packet(tmp_path/'source.txt');out=tmp_path/'out';calls=[];medical=[]
    def blind(stage,ctx,material,model):medical.append(copy.deepcopy(ctx));return f.model(stage,ctx,material,model)
    monkeypatch.setattr(producer,'call_model',blind)
    result=g.run(packet,out,invoke=n.NativeJson(out,invoke=provider(out,calls)))
    assert calls==['normalize','generate','source-0']and len(medical)==1 and result['manifest']['repairRounds']==0
    assert 'clinicalInput'in medical[0]and 'sourceAudit'not in medical[0]
    for stage in calls:n.check_file(stage,out/'.native'/stage/'work')
    n.validate_all(out,result);assert worker.completed_result(out,packet)==result
    assert g.run(packet,out,invoke=lambda *a:pytest.fail('must reuse completed stages'))==result


@pytest.mark.parametrize('problem',['receipt_path','receipt_hash','no_file','too_large','duplicate_key','nonfinite','turns','protected','material','schema','hardlink'])
def test_native_completion_never_accepts_unsafe_or_wrong_files(tmp_path,problem):
    out,packet,ctx=setup(tmp_path)
    def mutate(work,result,receipt):
        path=work/'result.json'
        if problem=='receipt_path':receipt['path']='../input.json'
        if problem=='receipt_hash':receipt['sha256']='0'*64
        if problem=='no_file':path.unlink()
        if problem=='too_large':path.write_bytes(b' '*(n.LIMIT+1));receipt['sha256']=n.sha(path)
        if problem=='duplicate_key':path.write_text('{"bank":{},"bank":{}}');receipt['sha256']=n.sha(path)
        if problem=='nonfinite':path.write_text('{"x":NaN}');receipt['sha256']=n.sha(path)
        if problem=='turns':result['turns']=0
        if problem=='protected':(work/'input.json').write_text('{}')
        if problem=='material':(work/'material/S1.md').write_text('changed')
        if problem=='schema':path.write_text('{}');receipt['sha256']=n.sha(path)
        if problem=='hardlink':
            path.unlink();os.link(work/'input.json',path);receipt['sha256']=n.sha(path)
        result['text']=json.dumps(receipt)
    native=n.NativeJson(out,invoke=provider(out,mutate=mutate))
    with pytest.raises((ValueError,OSError,jsonschema.ValidationError)):native('generate',ctx,out/'material',None)
    assert n.read(out/'.native/generate/journal.json')['status']=='failed'
    with pytest.raises(FileExistsError):native('generate',ctx,out/'material',None)


def test_timeout_keeps_partial_diagnostics_and_unknown_usage(tmp_path):
    out,packet,ctx=setup(tmp_path);calls=[]
    def fail(*args,**kwargs):
        calls.append(1)
        try:raise subprocess.TimeoutExpired('synthetic',1,output='{"type":"thread.started","thread_id":"synthetic"}\n{"type":"error","message":"Reconnecting..."}\n',stderr='Authorization: Bearer SECRET_VALUE access_token=SECRET_TWO sk-12345678901234')
        except subprocess.TimeoutExpired as cause:raise g.codex.SessionError('timeout')from cause
    native=n.NativeJson(out,invoke=fail)
    with pytest.raises(g.codex.SessionError):native('generate',ctx,out/'material',None)
    summary=n.read(out/'.native/generate/failure.json')
    assert summary['eventCounts']=={'thread.started':1,'error':1}and summary['partialUsageUnknown']is True
    log=(out/'.native/generate/stderr.log').read_text();assert 'SECRET_VALUE'not in log and 'SECRET_TWO'not in log and 'sk-12345678901234'not in log
    with pytest.raises(FileExistsError):native('generate',ctx,out/'material',None)
    assert len(calls)==1


@pytest.mark.parametrize('target',['provider','output','adapter','input','schema','receipt','journal','material','usage','remove_receipt'])
def test_changed_native_evidence_blocks_completed_publication(tmp_path,monkeypatch,target):
    packet=f.packet(tmp_path/'source.txt');out=tmp_path/'out';monkeypatch.setattr(producer,'call_model',f.model)
    result=g.run(packet,out,invoke=n.NativeJson(out,invoke=provider(out)))
    seat=out/'.native/generate';files={'provider':'provider.json','output':'output.json','adapter':'adapter.py','input':'work/input.json','schema':'work/acceptance.schema.json','receipt':'receipt.json','journal':'journal.json','material':'work/material/S1.md'}
    if target=='material':(seat/files[target]).chmod(0o600);(seat/files[target]).unlink()  # a read-only link (material-links/1): replaced, not written through
    if target in files:(seat/files[target]).write_text('{}')
    else:
        usage=n.read(out/'generate.usage.json')
        if target=='remove_receipt':usage.pop('fileReceipt')
        else:usage['usage']['output_tokens']+=1
        g.write(out/'generate.usage.json',usage)
    with pytest.raises((ValueError,OSError,jsonschema.ValidationError)):worker.completed_result(out,packet)


def test_blind_medical_uses_existing_adapter_without_file_tools(tmp_path,monkeypatch):
    seen=[];ctx={'bank':f.old.bank(),'clinicalInput':{'questions':[]}}
    monkeypatch.setattr(producer,'call_model',lambda *args:seen.append(args)or({'synthetic':True},{}))
    value=n.NativeJson(tmp_path,invoke=lambda *a,**k:pytest.fail('blind stage must not use workspace file transport'))('medical-0',ctx,tmp_path,None)
    assert value==({'synthetic':True},{})and seen[0][1]is ctx and not(tmp_path/'.native').exists()


def test_real_png_bytes_match_file_review_blind_and_learning(tmp_path,monkeypatch):
    import base64,fitz
    from studyez_contracts.roots.automation import packet_hash
    packet=f.packet();path=tmp_path/'shape.pdf'
    with fitz.open()as pdf:
        page=pdf.new_page(width=240,height=240);page.draw_rect(fitz.Rect(20,20,80,80),color=(0,0,1),fill=(0,0,1));pdf.save(path)
    packet['sources'][0].update(filename=path.name,localPath=str(path),sizeBytes=path.stat().st_size,sha256=n.sha(path));packet['inputHash']=packet_hash(packet)
    out=tmp_path/'out';clinical=[]
    def blind(stage,ctx,*args):clinical.append(ctx);return f.model(stage,ctx,*args)
    monkeypatch.setattr(producer,'call_model',blind)
    result=g.run(packet,out,invoke=n.NativeJson(out,invoke=provider(out)))
    image=result['document']['bank_snapshot']['questions'][0]['stimuli'][0];body=base64.b64decode(image['png_base64'])
    assert (out/'.native/source-0/work/material'/('stimulus-'+image['sha256']+'.png')).read_bytes()==body
    assert clinical[0]['bank']['questions'][0]['stimuli'][0]==image
    n.check_file('source-0',out/'.native/source-0/work')
    n.validate_all(out,result)


def test_repair_checker_permits_producer_accepted_new_required_question(tmp_path):
    out,packet,ctx=setup(tmp_path);brief=ctx['brief']
    ctx.update(sources=brief['sources'],lecture_id=brief['lecture_id'],previousAuthoring=f.author(brief,True),webResponse=f.old.web_response(packet['generationId']))
    value=f.author(brief,True);extra=copy.deepcopy(value['bank']['questions'][-1]);extra['question_id']='Q003';extra['question']='Additional synthetic recall?';value['bank']['questions'].append(extra)
    work=tmp_path/'repair-work';work.mkdir();g.write(work/'input.json',ctx);g.write(work/'acceptance.schema.json',n.c.AUTHOR);g.write(work/'result.json',value)
    n.check_file('repair-1',work)


def test_failed_check_is_sent_back_once_into_the_same_session_and_stays_verifiable(tmp_path,monkeypatch):
    """26110803 source-2 claimed one relation twice; the enforced checker now catches it in the call."""
    packet=f.packet(tmp_path/'source.txt');out=tmp_path/'out';prompts=[]
    monkeypatch.setattr(producer,'call_model',lambda stage,ctx,material,model:f.model(stage,ctx,material,model))
    base=provider(out)
    def run(prompt,**kwargs):
        work=kwargs['cwd'];stage=work.parent.name;prompts.append((stage,kwargs.get('resume')))
        if kwargs.get('resume'):  # the follow-up: remove the duplicate claim in the same files
            value=n.read(work/'result.json')
            for review in value['question_reviews']:review['relations']=review['relations'][:1]
            path=work/'result.json';path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
            return {'text':json.dumps({'path':'result.json','sha256':n.sha(path)}),'turns':2,'session_id':kwargs['resume'],
                    'usage':{'input_tokens':7,'output_tokens':3,'cache_read_input_tokens':0,'cache_creation_input_tokens':0},
                    'models':{kwargs['model']:3},'cost_usd':None,'duration_ms':2}
        result=base(prompt,**kwargs)
        if stage=='source-0':
            path=work/'result.json';value=n.read(path)
            review=value['question_reviews'][0];review['relations'].append({**review['relations'][0],'role':'provided','direction_ids':[]})
            path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
            result['text']=json.dumps({'path':'result.json','sha256':n.sha(path)})
        return result
    native=n.NativeJson(out,invoke=run);native.followups=True
    result=g.run(packet,out,invoke=native)
    assert ('source-0','synthetic-native')in prompts and sum(1 for s,r in prompts if r)==1
    seat=out/'.native'/'source-0'
    assert (seat/'provider-followup.json').exists() and 'duplicate'in n.read(seat/'check-failure.json')['error']
    assert n.read(out/'source-0.usage.json')['usage']['input_tokens']==107
    n.validate_all(out,result)


def test_speed_path_context_stage_runs_through_native_files_and_stays_verifiable(tmp_path,monkeypatch):
    from studyez_contracts.roots.automation import packet_hash
    packet=f.packet(tmp_path/'source.txt');packet['speedStages']=True;packet['inputHash']=packet_hash(packet);out=tmp_path/'out';calls=[]
    monkeypatch.setattr(producer,'call_model',lambda stage,ctx,material,model:f.model(stage,ctx,material,model))
    base=provider(out,calls)
    def run(prompt,**kwargs):
        work=kwargs['cwd'];stage=work.parent.name
        if stage.startswith('context-'):
            calls.append(stage);path=work/'result.json'
            path.write_text(json.dumps({'clinical_context_status':'consistent','clinical_context_problem':'none','clinical_context_reason':'synthetic'}),encoding='utf-8')
            return {'text':json.dumps({'path':'result.json','sha256':n.sha(path)}),'turns':1,'session_id':'synthetic-native',
                    'usage':{'input_tokens':5,'output_tokens':2,'cache_read_input_tokens':0,'cache_creation_input_tokens':0},
                    'models':{kwargs['model']:2},'cost_usd':None,'duration_ms':3}
        return base(prompt,**kwargs)
    result=g.run(packet,out,invoke=n.NativeJson(out,invoke=run))
    assert 'context-0'in calls and result['manifest']['contextStages']is True
    n.check_file('context-0',out/'.native'/'context-0'/'work')
    n.validate_all(out,result)


def image_packet(tmp_path):
    import fitz
    from studyez_contracts.roots.automation import packet_hash
    packet=f.packet();path=tmp_path/'shape.pdf'
    with fitz.open()as pdf:
        page=pdf.new_page(width=240,height=240);page.draw_rect(fitz.Rect(20,20,80,80),color=(0,0,1),fill=(0,0,1));pdf.save(path)
    packet['sources'][0].update(filename=path.name,localPath=str(path),sizeBytes=path.stat().st_size,sha256=n.sha(path));packet['inputHash']=packet_hash(packet)
    return packet


def test_repair_input_holds_authored_questions_not_rendered_images(tmp_path,monkeypatch):
    """26110901 사슬알균 repair-1: the input bank carried the renderer's `stimuli`; a model that copies unchanged
    questions verbatim (as told) wrote them back and the authoring schema rejected the whole repair."""
    packet=image_packet(tmp_path);out=tmp_path/'out';rounds=[]
    def blind(stage,ctx,*args):return f.model(stage,ctx,*args)
    monkeypatch.setattr(producer,'call_model',blind)
    base=provider(out)
    def run(prompt,**kwargs):
        work=kwargs['cwd'];stage=work.parent.name;result=base(prompt,**kwargs)
        path=work/'result.json';value=n.read(path)
        if stage=='source-0':value['question_reviews'][0]['verdict']='wrong'  # one real finding → repair-1
        if stage.startswith('repair-'):
            rounds.append(stage);given={q['question_id']:q for q in n.read(work/'input.json')['bank']['questions']}
            for q in value['bank']['questions']:  # copy unchanged questions verbatim, as the task instructs
                if 'stimuli'in given.get(q['question_id'],{}):q['stimuli']=copy.deepcopy(given[q['question_id']]['stimuli'])
        path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
        result['text']=json.dumps({'path':'result.json','sha256':n.sha(path)});return result
    result=g.run(packet,out,invoke=n.NativeJson(out,invoke=run))
    assert rounds and result['manifest']['repairRounds']>=1
    ctx=n.read(out/'repair-1.input.json')
    assert not any('stimuli'in q for q in ctx['bank']['questions']+ctx['previousAuthoring']['bank']['questions'])
    assert ctx['previousAuthoring']['visual_stimuli']  # the authored image choice still travels with the repair
    assert result['document']['bank_snapshot']['questions'][0]['stimuli']  # and the renderer still attaches it
    n.validate_all(out,result)


def test_schema_rejected_first_output_is_also_sent_back_once_into_the_same_session(tmp_path,monkeypatch):
    """26110901 repair-1: the schema check ran before the follow-up, so a schema-level error skipped it."""
    packet=f.packet(tmp_path/'source.txt');out=tmp_path/'out';prompts=[]
    monkeypatch.setattr(producer,'call_model',lambda stage,ctx,material,model:f.model(stage,ctx,material,model))
    base=provider(out)
    def run(prompt,**kwargs):
        work=kwargs['cwd'];stage=work.parent.name;prompts.append((stage,kwargs.get('resume')));path=work/'result.json'
        if kwargs.get('resume'):  # the follow-up removes the field the schema rejected
            value=n.read(path)
            for q in value['bank']['questions']:q.pop('stimuli',None)
            path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
            return {'text':json.dumps({'path':'result.json','sha256':n.sha(path)}),'turns':2,'session_id':kwargs['resume'],
                    'usage':{'input_tokens':7,'output_tokens':3,'cache_read_input_tokens':0,'cache_creation_input_tokens':0},
                    'models':{kwargs['model']:3},'cost_usd':None,'duration_ms':2}
        result=base(prompt,**kwargs)
        if stage=='generate':
            value=n.read(path);value['bank']['questions'][0]['stimuli']=[{'source_id':'S1'}]
            path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
            result['text']=json.dumps({'path':'result.json','sha256':n.sha(path)})
        return result
    native=n.NativeJson(out,invoke=run);native.followups=True
    result=g.run(packet,out,invoke=native)
    assert ('generate','synthetic-native')in prompts and sum(1 for s,r in prompts if r)==1
    assert 'stimuli'in n.read(out/'.native/generate/check-failure.json')['error']
    n.validate_all(out,result)


def test_model_file_with_utf8_bom_is_read_and_stays_verifiable(tmp_path,monkeypatch):
    """26110901 generation-2 repair-2 (the last round) wrote result.json with a UTF-8 BOM; strict utf-8 decoding
    failed the completed call. The bytes and receipt hash stay as written; only decoding tolerates one leading BOM."""
    packet=f.packet(tmp_path/'source.txt');out=tmp_path/'out'
    monkeypatch.setattr(producer,'call_model',lambda stage,ctx,material,model:f.model(stage,ctx,material,model))
    base=provider(out)
    def run(prompt,**kwargs):
        result=base(prompt,**kwargs);work=kwargs['cwd']
        if work.parent.name=='generate':
            path=work/'result.json';path.write_bytes(b'\xef\xbb\xbf'+path.read_bytes())
            result['text']=json.dumps({'path':'result.json','sha256':n.sha(path)})
        return result
    result=g.run(packet,out,invoke=n.NativeJson(out,invoke=run))
    assert (out/'.native/generate/output.json').read_bytes().startswith(b'\xef\xbb\xbf')
    n.validate_all(out,result)


def test_internal_ids_in_student_text_are_found_and_medical_notation_is_not():
    """26110901 사슬알균 repair outputs: explanations such as 「P018의 화농성 질환 분류 범위 보완.」 and
    「… Q015에서 통합 회상한다.」 told students the authoring history instead of the medicine."""
    from quizbank.authoring_text import internal_id_mentions
    brief={'concepts':[{'concept_id':'C001'},{'concept_id':'A'}],'points':[{'point_id':'P018'}],'relations':[],'targets':[]}
    q=lambda qid,**k:{'question_id':qid,'point_ids':['P018'],'question':'q','answer':'a','explanation':'e',
        'exam_rationale':'P018: learning_objective','options':[],'option_explanations':[],**k}
    bank={'questions':[q('Q014',explanation='성홍열 발진의 독소 이름은 Q015에서 통합 회상한다.'),
        q('Q015',explanation='CYP P450과 C5a peptidase, A군 항원은 의학 표기다.'),
        q('Q107',explanation='P018의 화농성 질환 분류 범위 보완.'),
        q('Q108',options=[{'option_id':'1','text':'C001 참조'}])]}
    found={(m['question_id'],m['field'],m['id'])for m in internal_id_mentions(bank,brief)}
    assert found=={('Q014','explanation','Q015'),('Q107','explanation','P018'),('Q108','options.text','C001')}


def test_internal_id_in_explanation_is_sent_back_once_into_the_same_session(tmp_path,monkeypatch):
    packet=f.packet(tmp_path/'source.txt');out=tmp_path/'out';prompts=[]
    monkeypatch.setattr(producer,'call_model',lambda stage,ctx,material,model:f.model(stage,ctx,material,model))
    base=provider(out)
    def run(prompt,**kwargs):
        work=kwargs['cwd'];stage=work.parent.name;prompts.append((stage,kwargs.get('resume')));path=work/'result.json'
        if kwargs.get('resume'):  # the follow-up writes the medical explanation instead of the authoring note
            value=n.read(path);value['bank']['questions'][0]['explanation']='Synthetic medical explanation 1'
            path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
            return {'text':json.dumps({'path':'result.json','sha256':n.sha(path)}),'turns':2,'session_id':kwargs['resume'],
                    'usage':{'input_tokens':7,'output_tokens':3,'cache_read_input_tokens':0,'cache_creation_input_tokens':0},
                    'models':{kwargs['model']:3},'cost_usd':None,'duration_ms':2}
        result=base(prompt,**kwargs)
        if stage=='generate':
            value=n.read(path);value['bank']['questions'][0]['explanation']='Q2에서 통합 회상한다.'
            path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
            result['text']=json.dumps({'path':'result.json','sha256':n.sha(path)})
        return result
    native=n.NativeJson(out,invoke=run);native.followups=True
    result=g.run(packet,out,invoke=native)
    assert sum(1 for s,r in prompts if r)==1 and 'Q1.explanation'in n.read(out/'.native/generate/check-failure.json')['error']
    assert result['document']['bank_snapshot']['questions'][0]['explanation']=='Synthetic medical explanation 1'
    n.validate_all(out,result)

def judged_nothing(path):
    """26110901 source-2: 「Incomplete independent review」, every verdict doubt, every check unknown."""
    value=n.read(path)
    for r in value['question_reviews']:r.update(verdict='doubt',suggested_answer='')
    for key in('direction_checks','relation_checks','target_checks'):
        for r in value[key]:r['status']='unknown'
    value['direction_evidence']=[]
    path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')

def test_review_that_judged_nothing_is_sent_back_once_and_then_fails_the_round(tmp_path,monkeypatch):
    packet=f.packet(tmp_path/'source.txt');out=tmp_path/'out';prompts=[]
    monkeypatch.setattr(producer,'call_model',lambda stage,ctx,material,model:f.model(stage,ctx,material,model))
    base=provider(out)
    def run(prompt,**kwargs):
        work=kwargs['cwd'];stage=work.parent.name;prompts.append((stage,kwargs.get('resume')));path=work/'result.json'
        if kwargs.get('resume'):  # the follow-up returns the same empty review
            return {'text':json.dumps({'path':'result.json','sha256':n.sha(path)}),'turns':2,'session_id':kwargs['resume'],
                    'usage':{'input_tokens':7,'output_tokens':3,'cache_read_input_tokens':0,'cache_creation_input_tokens':0},
                    'models':{kwargs['model']:3},'cost_usd':None,'duration_ms':2}
        result=base(prompt,**kwargs)
        if stage=='source-0':
            judged_nothing(path);result['text']=json.dumps({'path':'result.json','sha256':n.sha(path)})
        return result
    native=n.NativeJson(out,invoke=run);native.followups=True
    with pytest.raises(Exception,match='judged nothing'):g.run(packet,out,invoke=native)
    # review-retry/1: after the same-session follow-up, one fresh session; the first seat is archived.
    assert prompts.count(('source-0',None))==2 and sum(1 for s,r in prompts if r)==2
    assert 'judged nothing'in n.read(out/'.native/source-0/check-failure.json')['error']
    assert 'judged nothing'in n.read(out/'.retry-source-0/.native/source-0/check-failure.json')['error']
    ledger=n.read(out/'ledger.json')
    assert ledger['stages'].get('source-0',{}).get('status')!='completed'and 'medical-0'not in ledger['stages']
    assert [r['stage']for r in ledger['reviewRetries']]==['source-0']

def test_review_retry_reaches_a_result_through_the_native_adapter(tmp_path,monkeypatch):
    packet=f.packet(tmp_path/'source.txt');out=tmp_path/'out';prompts=[]
    monkeypatch.setattr(producer,'call_model',lambda stage,ctx,material,model:f.model(stage,ctx,material,model))
    base=provider(out)
    def run(prompt,**kwargs):
        work=kwargs['cwd'];stage=work.parent.name;prompts.append((stage,kwargs.get('resume')));path=work/'result.json'
        if kwargs.get('resume'):
            return {'text':json.dumps({'path':'result.json','sha256':n.sha(path)}),'turns':2,'session_id':kwargs['resume'],
                    'usage':{'input_tokens':7,'output_tokens':3,'cache_read_input_tokens':0,'cache_creation_input_tokens':0},
                    'models':{kwargs['model']:3},'cost_usd':None,'duration_ms':2}
        result=base(prompt,**kwargs)
        if stage=='source-0'and prompts.count(('source-0',None))==1:
            judged_nothing(path);result['text']=json.dumps({'path':'result.json','sha256':n.sha(path)})
        return result
    native=n.NativeJson(out,invoke=run);native.followups=True
    result=g.run(packet,out,invoke=native)
    assert prompts.count(('source-0',None))==2 and result['manifest']['reviewRetries'][0]['kind']=='empty-judgment'
    n.validate_all(out,result)
    (out/'.retry-source-0'/'source-0.raw.json').unlink()
    with pytest.raises(ValueError,match='retry'):n.validate_all(out,result)

def test_checker_python_is_the_first_the_sandbox_can_start_and_is_probed_once(tmp_path,monkeypatch):
    calls=[]
    monkeypatch.setattr(n,'_sandbox_python',n._UNPROBED)
    monkeypatch.setattr(n,'check_candidates',lambda:['uv-venv.exe','anaconda.exe','other.exe'])
    monkeypatch.setattr(n.g.codex,'sandbox_command',lambda args:['codex','sandbox',*args])
    def run(argv,**kwargs):
        calls.append(argv[2]);assert 'PYTHONHOME'not in kwargs['env']or kwargs['env']['PYTHONHOME']!='uv-home'
        ok=argv[2]=='anaconda.exe'
        return subprocess.CompletedProcess(argv,0 if ok else 1,n.CHECK_OK+'\n'if ok else'','permission denied (os error 5)')
    monkeypatch.setenv('PYTHONHOME','uv-home');monkeypatch.setenv('UV_INTERNAL__PYTHONHOME','uv-home')
    assert n.sandbox_python(tmp_path,run=run)=='anaconda.exe'and n.sandbox_python(tmp_path,run=run)=='anaconda.exe'
    assert calls==['uv-venv.exe','anaconda.exe']
    assert 'anaconda.exe with argument check_result.py'in n.check_instruction('anaconda.exe')
    monkeypatch.setattr(n,'_sandbox_python',n._UNPROBED)
    assert n.sandbox_python(tmp_path,run=lambda argv,**kw:subprocess.CompletedProcess(argv,1,'',''))is None
    assert 'never stop or shorten the review'in n.check_instruction(None)

def test_codex_children_lose_only_the_uv_launchers_own_pythonhome(monkeypatch):
    from studyez_llm import codex
    monkeypatch.setenv('PYTHONHOME','C:/uv/python');monkeypatch.setenv('UV_INTERNAL__PYTHONHOME','C:/uv/python')
    env=codex.child_env();assert 'PYTHONHOME'not in env and 'UV_INTERNAL__PYTHONHOME'not in env
    monkeypatch.delenv('UV_INTERNAL__PYTHONHOME');monkeypatch.setenv('PYTHONHOME','C:/chosen')
    assert codex.child_env()['PYTHONHOME']=='C:/chosen'


def test_review_stages_get_every_page_and_stimulus_image_in_their_first_message(tmp_path,monkeypatch):
    """26110801–26110901: the 13 source reviews that completed opened every page image; the 6 that gave up
    opened 0–8 and declared the review incomplete. The images are attached, so opening them is no choice."""
    packet=image_packet(tmp_path);packet['speedStages']=True
    from studyez_contracts.roots.automation import packet_hash
    packet['inputHash']=packet_hash(packet);out=tmp_path/'out';sent={}
    monkeypatch.setattr(producer,'call_model',lambda stage,ctx,*args:f.model(stage,ctx,*args))
    base=provider(out)
    def run(prompt,**kwargs):
        work=kwargs['cwd'];stage=work.parent.name
        sent[stage]=([p.name for p in kwargs.get('images',[])],prompt,{p.name:n.sha(p)for p in kwargs.get('images',[])})
        if stage.startswith('context-'):
            path=work/'result.json'
            path.write_text(json.dumps({'clinical_context_status':'consistent','clinical_context_problem':'none','clinical_context_reason':'synthetic'}),encoding='utf-8')
            return {'text':json.dumps({'path':'result.json','sha256':n.sha(path)}),'turns':1,'session_id':'synthetic-native',
                'usage':{'input_tokens':1,'output_tokens':1,'cache_read_input_tokens':0,'cache_creation_input_tokens':0},'models':{kwargs['model']:1},'cost_usd':None,'duration_ms':1}
        return base(prompt,**kwargs)
    result=g.run(packet,out,invoke=n.NativeJson(out,invoke=run))
    pages=sorted(p.name for p in (out/'material').glob('S*-[0-9][0-9][0-9][0-9].png'))
    stimuli=['stimulus-'+s['sha256']+'.png'for q in result['document']['bank_snapshot']['questions']for s in q.get('stimuli',[])]
    assert pages and stimuli
    for stage in('context-0','source-0'):
        names,prompt,hashes=sent[stage]
        assert names==pages+stimuli and all(name in prompt for name in names)
        assert all(hashes[k]==n.sha(out/'material'/k)for k in names)  # the same bytes the files hold
        assert n.read(out/'.native'/stage/'receipt.json')['proof']['attachedImages']==[{'file':k,'sha256':hashes[k]}for k in names]
    assert sent['normalize'][0]==[]and sent['generate'][0]==[]
    n.validate_all(out,result)

def test_ledger_read_tolerates_the_other_review_thread_replacing_it(tmp_path,monkeypatch):
    """source ‖ medical: one thread's atomic ledger replace briefly denies the other's read on Windows."""
    (tmp_path/'ledger.json').write_text(json.dumps({'stages':{}}),encoding='utf-8')
    real=n.read;denied=[]
    def flaky(path):
        if len(denied)<2:denied.append(path);raise PermissionError(13,'Permission denied',str(path))
        return real(path)
    monkeypatch.setattr(n,'read',flaky);monkeypatch.setattr(n.time,'sleep',lambda s:None)
    n.require_unblocked(tmp_path)
    assert len(denied)==2
    denied.clear();monkeypatch.setattr(n,'read',lambda path:(_ for _ in()).throw(PermissionError(13,'Permission denied')))
    with pytest.raises(PermissionError):n.require_unblocked(tmp_path)


def test_text_that_lost_its_korean_in_a_shell_pipe_is_sent_back(tmp_path):
    """261102_02 context-0 (2026-11-10): a PowerShell here-string piped into python replaced every Hangul character
    with "?"; the judgment's reason was accepted unreadable."""
    lost='CF01?CF03? source_conflicts? ?? ID? ???? ?? ??? ?? ??? ?????, clinical_conflicts.facts? ???? ?? ????? ??? ??? ?? ??.'
    assert n.garbled({'rows':[{'reason':'정상'},{'reason':lost}]})==lost
    assert n.garbled({'a':'�'})=='�'
    for fine in('왜 그런가? 원본 p3에 있다.','Is it A? Or B? See p3.','','판정: 무엇이 맞는가? 강의 본문이 맞다. 족보는?'):
        assert n.garbled({'x':[fine]})is None
