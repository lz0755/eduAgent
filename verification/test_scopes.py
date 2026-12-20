"""Exercise the two V2.2 standalone path checkers only in throw-away Git repositories."""
import concurrent.futures, json, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TASKS = [f'P{i}.{k}' for i, n in enumerate([1,3,3,3,5,3,2,2,2]) for k in range(1,n+1)]
NO_HTTP = {'P1.3','P4.4','P4.5','P8.1','P8.2'}
R = 'src/modules/qa/components/RefusalActions.vue'
O = 'contracts/openapi.json'
L = 'contracts/contract.lock.json'

def verify(side):
    isweb = side == 'fe'
    repo_name = 'eduagent-web' if isweb else 'eduagent-api'
    tool = ROOT.parent / repo_name / 'tools' / 'check_scope.py'
    with tempfile.TemporaryDirectory() as root:
        basepath = Path(root)
        repo = basepath/repo_name
        repo.mkdir()
        def git(*args, stdin=None):
            return subprocess.check_output(['git',*args], cwd=repo, input=stdin).decode().strip()
        git('init','-q')
        git('config','user.name','EduAgent scope test')
        git('config','user.email','scope@example.invalid')
        def make(path, data='initial'):
            p=repo/path
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text(data)
        existing = [O,'README.md','tools/check_scope.py']
        existing+= [R,L] if isweb else ['migrations/p2/p2_2_a.py']
        for p in existing: make(p)
        git('add','.')
        git('commit','-qm','base')
        base = git('rev-parse','HEAD')
        blob = git('hash-object','-w','--stdin',stdin=b'new')
        def candidate(entries,ancestor=base):
            git('read-tree',base)
            for path in entries:
                delete=path.startswith('-')
                if delete: git('update-index','--force-remove','--',path[1:])
                else:
                    mod,obj,name='100644',blob,path
                    if path.startswith('@'): mod,name='120000',path[1:]
                    if path.startswith('~'): mod,obj,name='160000',base,path[1:]
                    git('update-index','--add','--cacheinfo',mod,obj,name)
            tree=git('write-tree')
            git('read-tree',base)
            return git('commit-tree',tree,*(['-p',ancestor] if ancestor else []),'-m','case')
        counts=[0,0]
        done=set()
        checks=[]
        def check(t,paths,ok,*,permit=None,skip=False,local=False,sha=None,ancestor=base,start=repo,code=None,why=''):
            if isinstance(paths,str): paths=[paths]
            if not local and sha is None: sha=candidate(paths,ancestor)
            payload=dict(task=t,base=base,repo=repo_name,files=[p.lstrip('-@~') for p in paths])
            if permit is not None: payload.update(permit)
            pf=basepath/'permit.json'
            pf.write_text(json.dumps(payload))
            cmd=[sys.executable,str(tool),'--task',t,'--base',base]
            if not local: cmd+=['--head',sha]
            if not skip: cmd+=['--permit',str(pf)]
            r=subprocess.run(cmd,capture_output=True,text=True,cwd=start)
            want=code or ('LOCAL_PRECHECK_ONLY' if local else 'PATH_CHECK_OK')
            assert r.returncode==(0 if ok else 2),(t,paths,r.stdout,r.stderr,why)
            if ok: assert r.stdout.startswith(want),(want,r.stdout)
            else: assert r.stderr.startswith('BLOCKED'),r.stderr
            done.add(t)
            counts[int(ok)]+=1
            checks.append(f'{t} {"ok" if ok else "deny"} {why} {paths}')
        for t in TASKS:
            st=t.split('.')[0].lower()
            f=f'tests/contract/{st}/sample.ts' if isweb else f'tests/{st}/test_sample.py'
            if isweb and t=='P4.4':
                check(t,[],True,sha=base,code='NO_CHANGE')
            else: check(t,f,True)
            check(t,'apps/api/main.py' if isweb else 'src/main.ts',False)
            check(t,[O,L] if isweb else O,t not in NO_HTTP)
            if isweb: check(t,'package.json',t in {'P0.1','P6.1'})
            else: check(t,f'contracts/examples/{st}/x.json',t not in NO_HTTP)
        p='src/modules/qa/answer.ts' if isweb else 'modules/qa/answer.py'
        t='P1.2'
        for extra in ['tools/check_scope.py','docs/gates/G0.json','.github/workflows/a.yml',
                      'tests/unit/p7/b.ts' if isweb else 'tests/p7/c.py',
                      'docs/tasks/P1.3/notes.md','apps/web/src/main.ts']:
            check(t,[p,extra],False)
        check(t,p,True)
        check(t,p,False,skip=True,why='no permit')
        check(t,p,False,ancestor=None,why='unrelated head')
        check(t,p,False,start=repo/'tools',why='wrong cwd')
        check(t,p,False,permit={'repo':'other'},why='wrong repo')
        check(t,p,False,permit={'task':'P2.1'},why='wrong task')
        check(t,p,False,permit={'base':'a'*40},why='wrong base')
        check(t,p,False,permit={'files':[]},why='no scope')
        check(t,p,False,permit={'files':[p,p]},why='duplicate')
        check(t,p,False,permit={'files':[p,p+'/../oops']},why='noncanonical path')
        check(t,p,False,permit={'files':[p,'docs/gates/G1.json']},why='overbroad permit')
        check(t,p,False,permit={'files':[p,p+'*']},why='wildcard')
        check(t,[],False,sha=base)
        check(t,'@'+p,False,why='symlink')
        check(t,'~'+p,False,why='gitlink')
        check(t,[p,'-tools/check_scope.py'],False,why='deleted protected file')
        check('P8.1','docs/release/summary.md',False)
        check('P8.2','docs/release/summary.md',True)
        check('P8.2',p,False)
        if isweb:
            check(t,O,False)
            check(t,L,False)
            check(t,['-'+O,'-'+L],False)
            check('P5.1',R,True)
            check('P5.1','-'+R,False)
            check('P5.1',p,False)
            check('P5.2',R,False)
            check('P1.1','src/modules/materials/Material.vue',True)
            check('P5.3','src/modules/tickets/Review.vue',True)
            check('P4.4','tests/contract/p4/check.ts',False)
            check('P4.4',[],False,why='different sha, same tree')
            check('P4.4',[],False,sha=base,permit={'files':['README.md']})
            check('P4.4',[],False,sha=base,skip=True)
            check('P4.4',[],False,local=True)
            make('untracked')
            check('P4.4',[],False,sha=base,why='dirty')
            (repo/'untracked').unlink()
            check('P0.1','src/shell/Login.vue',True)
            check('P1.2','src/shell/Login.vue',False)
            check('P8.1','mocks/p8/fixture.ts',False)
            check('P1.2','mocks/p1/fixture.ts',True)
            check('P3.3','src/modules/resume/Feedback.vue',False)
            check('P3.3','src/modules/interview/Consent.vue',True)
            check('P0.1','src/routes.ts',True)
            check('P4.2','src/routes.ts',False)
            check('P6.1','src/routes.ts',True)
        else:
            check(t,'-'+O,False)
            check('P2.2','migrations/p2/p2_2_a.py',False)
            check('P2.2','-migrations/p2/p2_2_a.py',False)
            check('P2.2','migrations/p2/p2_2_b.py',True)
            check('P2.2','migrations/p2/p2_3_c.sql',False)
            check('P2.2','migrations/p7/p7_2_c.sql',False)
            check('P4.4','training/diagnosis/train.py',True)
            check('P4.4','modules/learning_plan/service.py',False)
            check('P4.5','training/diagnosis/train.py',False)
            check('P1.1','shared/models/adapter.py',False)
            check('P1.2','shared/models/adapter.py',True)
            check('P2.1','workers/main.py',True)
            check('P2.2','workers/main.py',False)
            check('P2.1','workers/grading/runner.py',True)
            check('P2.1','workers/reports/runner.py',False)
            check('P5.3','workers/tickets/job.py',False)
            check('P7.2','workers/reports/runner.py',True)
            check('P0.1','apps/api/seed.py',True)
            check('P1.1','apps/api/seed.py',False)
            check('P7.2','compose.yaml',True)
            check('P7.1','compose.yaml',False)
            check('P7.2','uv.lock',True)
            check('P5.2','uv.lock',False)
            check('P5.1','apps/api/qa/adapter.py',False)
            check('P5.3','modules/materials/adapter.py',False)
        make(p)
        check(t,p,True,local=True)
        check(t,p,True,local=True,skip=True)
        make('oops.py')
        check(t,[p,'oops.py'],False,local=True)
        git('add','oops.py')
        (repo/'oops.py').unlink()
        check(t,[p,'oops.py'],False,local=True,why='staged only')
        assert done==set(TASKS)
        summary=f'{repo_name} {sum(counts)} checks passed, {counts[1]} allowed, {counts[0]} denied, {len(done)} tasks'
        (ROOT/(side+'_probe.log')).write_text('\n'.join(checks+[summary,'']))
        return summary

if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as e:
        for summary in e.map(verify,['fe','be']):
            print(summary)
