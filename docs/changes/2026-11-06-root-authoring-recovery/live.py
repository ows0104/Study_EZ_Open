"""Freeze pre-recovery evidence; verify actual final results without model calls."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT.parents[1]/'runs/_e2e/26110507'
# Final endocarditis uses the separately tested tier/cache compatibility
# candidate; CNS keeps its original runtime. Read both through the latest
# compatible validator, retaining their different actual runtime hashes.
selection=json.loads((OUT/'runtime-selection.json').read_text(encoding='utf-8'))if (OUT/'runtime-selection.json').exists()else{}
validator=Path(selection.get('root',ROOT)).resolve()
assert validator in {ROOT.resolve(),(ROOT.parent/'root-tier-transport').resolve()}
sys.path.insert(0,str(validator))
from quizbank.connection_generate import write
from runner.root_native_json import validate_all
from studyez_contracts.roots import document_hash
from studyez_contracts.roots.automation import validate_result
SLUGS=('endocarditis','cns-infection')
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def prepare():
    target=OUT/'recovery-evidence';assert not target.exists();target.mkdir()
    manifests=[]
    for slug in SLUGS:
        folder=OUT/slug;ledger=read(folder/'ledger.json')
        assert ledger['repairRounds']==1 and not ledger.get('authoringRecoveries')
        assert [k for k,v in ledger['stages'].items()if v['status']=='failed']==[
            'generate'if slug=='endocarditis'else'repair-1']
        archive=target/(slug+'-prior-ledger.json');archive.write_bytes((folder/'ledger.json').read_bytes())
        manifests.append({'slug':slug,'priorLedgerHash':document_hash(ledger),'ledgerArchiveSha256':sha(archive),
            'files':{p.relative_to(folder).as_posix():sha(p)for p in folder.rglob('*')if p.is_file()and p.name!='ledger.json'}})
    write(target/'inputs.json',{'experiments':manifests,'runtimeRoot':str(ROOT),'runtimeRevision':'de1fcf73'})
    write(OUT/'runtime-selection.json',{'root':str(ROOT),'revision':'de1fcf73',
        'authorization':'Current user approved authoring recovery and continuing both-lecture E2E; original budgets retained.'})
    print('Original failed ledgers and all pre-recovery files frozen; no model calls.')

def verify():
    target=OUT/'recovery-evidence';manifest=read(target/'inputs.json');results=[]
    for row in manifest['experiments']:
        slug=row['slug'];folder=OUT/slug
        assert sha(target/(slug+'-prior-ledger.json'))==row['ledgerArchiveSha256']
        for name,digest in row['files'].items():assert sha(folder/name)==digest,'Changed pre-recovery file: '+slug+'/'+name
        packet=read(folder/'packet.json');ledger=read(folder/'ledger.json')
        result=read(folder/'result.json')if (folder/'result.json').exists()else None
        if result:
            validate_result(result,packet);validate_all(folder,result)
            assert result['manifest']['runtimeHash']==ledger['identity']
        else:
            assert slug=='endocarditis'
            combined=read(target/'final-verification.json')
            evidence=next(x for x in combined['results']if x['slug']==slug)
            assert evidence['status']=='held-invalid-bank'and evidence['finalSourceAndMedicalReviewsCompleted']
        recovery=ledger['authoringRecoveries'][0]['proof']
        assert recovery['priorLedgerHash']==row['priorLedgerHash']and recovery['priorLedger']['repairRounds']==1
        assert 1<=ledger['repairRounds']<=3
        results.append({'slug':slug,'questions':len(result['document']['bank_snapshot']['questions'])if result else evidence['questions'],
            'preparedTasks':len(result['document']['tasks'])if result else 0,'repairRounds':ledger['repairRounds'],
            'status':'ready'if result else 'held-invalid-bank',
            'mode':recovery['mode'],'priorFailurePreserved':True,'oldFilesPreserved':len(row['files']),
            'actualRuntimeHash':ledger['identity'],
            'resultSha256':sha(folder/'result.json')if result else None})
    write(target/'verification.json',{'results':results,'originalModelCallsNotReplayed':True,'productionChanged':False})
    print(json.dumps(results,ensure_ascii=True))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','verify']);a=p.parse_args()
    {'prepare':prepare,'verify':verify}[a.action]()
