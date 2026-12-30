from pathlib import Path
import os,sys,json,time,uuid
folder=Path.cwd().resolve()
assert (folder/'mcp/fanqie_mcp.py').is_file()
scratch=folder.parent/('read-'+uuid.uuid4().hex)
for k in ['EXPORT','JOB','DOWNLOAD','BOOKSHELF']:os.environ['FANQIE_'+k+'_DIR']=str(scratch/k)
sys.path.insert(0,str(folder/'mcp'))
import fanqie_mcp as m
R={}
def call(n,**kw):
 time.sleep(.5)
 r=m._handle_tools_call({'name':n,'arguments':kw})
 assert not r.get('isError'),n
 return json.loads(r['content'][0]['text'])
for name,kw in [('app_rank',dict(rank='gift_male',group='gift')),('app_rank',dict(rank='app_recommend'))]:
 r=call(name,**kw,prepare_export=True)
 s=r['page_summary']
 p=s.get('resume') or {}
 test={'count':r['count'],'pagination_fields':list(r['pagination']),'more':r['pagination'].get('has_more'),'stop':s['stop_reason'],'partial':s['partial'],'null_args':[k for k in p if p[k] is None],'snapshot_partial':r['export_snapshot'].get('partial')}
 if kw['rank']=='gift_male':
  sr=r['export_snapshot']
  rr=m._handle_tools_call({'name':'export_books','arguments':dict(snapshot_id=sr['snapshot_id'],format='json',filename='check.json')})
  test['default_export_error']=bool(rr.get('isError'))
  if test['more']:
   second=call(name,**kw,page_index=1)
   test['second_count']=second['count']
   test['different']=set(i['book_id'] for i in second['books'])!=set(i['book_id'] for i in r['books'])
 R[kw['rank']]=test
print(json.dumps(R))