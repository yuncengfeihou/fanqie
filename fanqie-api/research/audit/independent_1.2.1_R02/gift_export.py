"""从标准 ZIP 解压后的 fanqie-agent 根运行。模拟礼物榜网络层，保留真实解析、快照及导出。"""
from pathlib import Path
import os,sys,json,csv,uuid,shutil
folder=Path.cwd().resolve()
assert (folder/'mcp/fanqie_mcp.py').is_file()
scratch=folder.parent/('gift-check-'+uuid.uuid4().hex)
scratch.mkdir()
for k in ['EXPORT','JOB','DOWNLOAD','BOOKSHELF']:
    os.environ['FANQIE_'+k+'_DIR']=str(scratch/k)
sys.path.insert(0,str(folder/'mcp'))
import fanqie_mcp as m
calls=[]
def fake(path,q):
    assert path=='/reading/ugc/praise/rank/v1/'
    idx=q['page_index']
    calls.append(idx)
    return dict(data=dict(has_more=idx<2,book_list=[dict(book=dict(book_id=str(100001+idx),book_name='合成'+str(idx)))]))
m.get_client()._app_get=fake
def call(n,**kw):
    r=m._handle_tools_call({'name':n,'arguments':kw})
    if r.get('isError'):
        return {'error':r['content'][0]['text'][:120]}
    return json.loads(r['content'][0]['text'])
def check(start,pages):
    calls.clear()
    args=dict(rank='gift_male',group='gift',page_index=start,prepare_export=True)
    if pages is not None:
        args['pages']=pages
    r=call('app_rank',**args)
    summary=r['page_summary']
    snap=r['export_snapshot']
    ids=[b['book_id'] for b in r['books']]
    expected=list(range(start,start+(pages or 1)))
    result=dict(pages=pages,start=start,requests=calls.copy(),ids=ids,stop=summary['stop_reason'],
                partial=summary['partial'],snapshot_partial=snap['partial'],resume=summary['resume'])
    ok=calls==expected and ids==[str(100001+i) for i in expected]
    if expected[-1]<2:
        ok &= summary['stop_reason']=='page_limit' and (summary['resume'] or {}).get('page_index')==expected[-1]+1
    else:
        ok &= summary['stop_reason']=='exhausted' and summary['resume'] is None
    ok &= not summary['partial'] and not snap['partial']
    for fmt in ['json','csv']:
        filename='try_'+str(start)+'_'+str(pages)+'.'+fmt
        x=call('export_books',snapshot_id=snap['snapshot_id'],filename=filename,format=fmt)
        f=scratch/'EXPORT'/filename
        result[fmt]=dict(written=f.is_file(),error=x.get('error'),rows=x.get('rows_written'))
        if f.is_file():
            with f.open(encoding='utf-8-sig',newline='') as h:
                rows=json.load(h) if fmt=='json' else list(csv.DictReader(h))
            ok &= [b['book_id'] for b in rows]==ids and len(ids)==x.get('rows_written')
        else:
            ok=False
    result['refetch']=calls!=result['requests']
    ok &= not result['refetch']
    if summary['resume']:
        other=call('app_rank',**summary['resume'])
        result['replay_ids']=[b['book_id'] for b in other.get('books',[])]
        ok &= result['replay_ids']==[str(100002+expected[-1])]
    result['passed']=ok
    return result
try:
    results=[check(start,pages) for start,pages in [(0,None),(0,1),(1,1),(2,1),(0,2)]]
    print(json.dumps(results,ensure_ascii=False))
    sys.exit(0 if all(r['passed'] for r in results) else 1)
finally:
    assert scratch.resolve().parent==folder.parent and not scratch.is_symlink()
    shutil.rmtree(scratch)
