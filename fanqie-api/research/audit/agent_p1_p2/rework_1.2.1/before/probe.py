"""从解压的标准包根执行。仅使用合成数据，写入独立临时目录。"""
from pathlib import Path
import csv,json,os,sys,threading,time,uuid
folder=Path.cwd().resolve()
assert (folder/'mcp/fanqie_mcp.py').is_file()
scratch=folder.parent/('probe-'+uuid.uuid4().hex)
scratch.mkdir()
for k in ['EXPORT','JOB','DOWNLOAD','BOOKSHELF']:os.environ['FANQIE_'+k+'_DIR']=str(scratch/k)
sys.path.insert(0,str(folder/'mcp'))
import fanqie_mcp as m,download_jobs as dj
from types import SimpleNamespace
R={}
def call(n,**kw):
 r=m._handle_tools_call({'name':n,'arguments':kw})
 if r.get('isError'):return {'error':True}
 return json.loads(r['content'][0]['text'])
c=m.get_client()
ids=['0001234567890123456','100002','100003']
calls=[]
def search(path,q):
 calls.append(q.copy())
 i=q['offset']//2
 return dict(search_tabs=[dict(tab_type=3,has_more=True,next_offset=2*i+2,search_id='s'+str(i),passback='p'+str(i),data=[dict(book_name='=合成/书',book_id=b,word_number='12345',read_count='6789') for b in ids[i:i+2]])])
c._app_get=search
r=call('search',query='合成',pages=2,prepare_export=True)
s=r['page_summary']
R['search']=[s[k] for k in ('received','duplicates','unique','stop_reason')]+[calls[1]['search_id']=='s0' and calls[1]['passback']=='p0']
assert [b['book_id'] for b in r['books']]==ids
def export(r,stem,partial=False):
 files=[]
 for fmt in ['json','csv']:
  name=stem+'.'+fmt
  rec=call('export_books',format=fmt,snapshot_id=r['export_snapshot']['snapshot_id'],filename=name,allow_partial=partial)
  p=scratch/'EXPORT'/name
  assert p.stat().st_size==rec['bytes'],rec.keys()
  with p.open(encoding='utf-8-sig',newline='') as f:files.append(json.load(f) if fmt=='json' else list(csv.DictReader(f)))
 return files
j,t=export(r,'brief')
R['brief_extra_json']={k:v for k,v in j[0].items() if v not in (None,'') and k not in r['books'][0] and k not in ('source','observed_at')}
R['brief_extra_csv']={k:v for k,v in t[0].items() if k in R['brief_extra_json']}
R['ids_guard_no_refetch']=[[b['book_id'] for b in j]==[b['book_id'] for b in t]==ids,t[0]['title'].startswith("'="),len(calls)==2]
def timeout(path,q):
 if q['offset']:raise TimeoutError('PRIVATE_EXAMPLE')
 return search(path,q)
c._app_get=timeout
r=call('search',query='合成',pages=2,prepare_export=True)
s=r['page_summary']
R['partial']=[s['stop_reason'],s['failed_page'],s['resume']['offset'],r['count'],'PRIVATE_EXAMPLE' not in str(r)]
snap=r['export_snapshot']['snapshot_id']
R['reject_partial']=call('export_books',snapshot_id=snap,format='json',filename='no.json').get('error') and not (scratch/'EXPORT/no.json').exists()
R['allowed_partial']=call('export_books',snapshot_id=snap,format='json',filename='yes.json',allow_partial=True).get('failed_pages')
c._app_get=lambda path,q:dict(search_tabs=[dict(tab_type=2,data=[dict(book_name='错页',book_id=ids[0])])])
R['wrong_tab_rejected']=call('search',query='合成',pages=2).get('error')
def comments(path,body):
 cur=body['cursor']
 return dict(data=dict(common_list_info=dict(total=55,has_more=True,cursor='A' if cur=='0' else '0'),extra=dict(score_cnt=111),data_list=[dict(comment=dict(comment_id='10000'+cur))]))
c._app_post_json=comments
for pages in [2,3]:
 r=call('book_comments',book_id=ids[1],pages=pages)
 s=r['page_summary']
 R['cursor_cycle_pages_'+str(pages)]=[s['pages_fetched'],s['stop_reason'],s['partial'],s['resume'] is None,r['total'],r['score_count']]
r=call('book_comments',book_id=ids[1],pages=2,sort='latest')
R['latest_null']=[r.get(k) is None for k in ('total','score_count','comment_count')]
def fake(b,include_comment_summary):
 if b==ids[2]:raise TimeoutError('PRIVATE_EXAMPLE')
 return dict(book_id=b,title='合成',score=0,author='未选择',comment_count=23,score_count=45,comments_error='PRIVATE_EXAMPLE' if b==ids[1] and include_comment_summary else None)
c.book_detail=fake
r=call('batch_book_detail',book_ids=[ids[0],ids[1],ids[0],ids[2]],prepare_export=True)
R['batch']=[(v['status'],v['input_indices']) for v in r['items']]+['PRIVATE_EXAMPLE' not in str(r)]
r=call('batch_book_detail',book_ids=ids[:2],fields=['title','score'],prepare_export=True)
j,t=export(r,'batch')
R['batch_projection']=[j[0]['author'] is None,t[0]['author']=='',j[0]['score']==0]
started=threading.Event();release=threading.Event()
def hold(*args,**kwargs):
 started.set()
 release.wait(10)
 kwargs['should_cancel']()
 raise RuntimeError('unexpected')
manager=dj.JobManager(scratch/'JOB',lambda:SimpleNamespace(download_book=hold))
m._JOB_MANAGER=manager
def job(action,**kwargs):return call('download_job',action=action,**kwargs)
times={}
def measure(key,fn):
 t=time.perf_counter()
 x=fn()
 times[key]=round((time.perf_counter()-t)*1000,3)
 assert x.get('error') is not True,key
 return x
try:
 x=job('submit',book_id='900001');assert started.wait(3),x
 y=measure('submit',lambda:job('submit',book_id='900002'))
 for i in range(3,7):assert job('submit',book_id='90000'+str(i))['status']=='queued'
 R['queue_full']=job('submit',book_id='900007').get('error')
 R['dedup']=job('submit',book_id='900001')['job_id']==x['job_id']
 R['get']=measure('get',lambda:job('get',job_id=x['job_id']))['status']
 R['list']=measure('list',lambda:job('list'))['count']
 measure('catalog',lambda:call('catalog'))
 R['queued_cancel']=measure('cancel',lambda:job('cancel',job_id=y['job_id']))['status']
 for v in job('list')['jobs']:job('cancel',job_id=v['job_id'])
 R['ms']=times
finally:
 release.set()
 manager.close()
print(json.dumps(R,ensure_ascii=False,indent=2))
