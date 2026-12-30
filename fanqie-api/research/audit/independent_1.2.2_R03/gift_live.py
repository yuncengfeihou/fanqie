"""在独立标准 ZIP 解压根执行，实网只查询两页礼物榜，不留书目内容。"""
import sys, os, json, uuid, subprocess, csv, shutil, time
from pathlib import Path

base=Path.cwd().resolve()
assert (base/'mcp/fanqie_mcp.py').is_file()
scratch=base.parent/('gift-live-'+uuid.uuid4().hex)
scratch.mkdir()
env={k:v for k,v in os.environ.items() if not k.startswith('FANQIE_') and k!='PYTHONPATH'}
for key in ['EXPORT','JOB','BOOKSHELF','DOWNLOAD']:
    env['FANQIE_'+key+'_DIR']=str(scratch/key)
proc=subprocess.Popen([sys.executable,'-B','-X','utf8','mcp/fanqie_mcp.py'],stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE,encoding='utf-8',env=env)
seq=0
def send(method,params,notify=False):
    global seq
    seq+=1
    message=dict(jsonrpc='2.0',method=method,params=params)
    if not notify:message['id']=seq
    proc.stdin.write(json.dumps(message)+'\n')
    proc.stdin.flush()
    if not notify:
        response=json.loads(proc.stdout.readline())
        assert response['id']==seq
        return response['result']
def tool(name,**args):
    result=send('tools/call',dict(name=name,arguments=args))
    assert not result.get('isError'), name
    return json.loads(result['content'][0]['text'])
try:
    version=send('initialize',dict(protocolVersion='2024-11-05',capabilities={},
                 clientInfo=dict(name='gift-review',version='1')))['serverInfo']['version']
    send('notifications/initialized',{},True)
    first=tool('app_rank',rank='gift_male',prepare_export=True)
    snap=first['export_snapshot']
    summary=first['page_summary']
    assert not snap['partial'] and not summary['partial'] and summary['stop_reason']=='page_limit'
    assert summary['resume']['page_index']==1
    rows=first['books']
    assert rows
    report=dict(version=version,rank='gift_male',first=len(rows),stop=summary['stop_reason'],
                partial=snap['partial'],resume_page=summary['resume']['page_index'])
    for fmt in ('json','csv'):
        name='single.'+fmt
        rec=tool('export_books',snapshot_id=snap['snapshot_id'],format=fmt,filename=name)
        p=scratch/'EXPORT'/name
        assert p.stat().st_size==rec['bytes'] and rec['rows_written']==len(rows)
        with p.open(encoding='utf-8-sig',newline='') as f:
            items=json.load(f) if fmt=='json' else list(csv.DictReader(f))
        assert [x['book_id'] for x in rows]==[x['book_id'] for x in items]
        assert all(x['title']==y['title'] and all(y[k] in (None,'') for k in ['word_count','read_count']) for x,y in zip(rows,items))
        report[fmt]=dict(count=len(items),ids_titles_match=True,brief_ok=True)
    time.sleep(.5)
    second=tool('app_rank',**summary['resume'])
    assert second['books'] and second['pagination']['page_index']==1
    report['second']=len(second['books'])
    report['different']=[x['book_id'] for x in rows]!=[x['book_id'] for x in second['books']]
    assert report['different']
    print(json.dumps(report))
finally:
    proc.stdin.close()
    proc.wait(timeout=15)
    assert scratch.resolve().parent==base.parent and not scratch.is_symlink()
    shutil.rmtree(scratch)
