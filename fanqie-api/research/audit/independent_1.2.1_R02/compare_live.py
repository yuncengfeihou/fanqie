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
r=call('search',query='悬疑',pages=2)
ids=[b['book_id'] for b in r['books']]
s=r['page_summary']
R['search']=[r['actual_tab_type'],len(ids),s['pages_fetched'],s['stop_reason'],len(set(ids))]
assert r['actual_tab_type']==3 and len(ids)==len(set(ids)) and s['pages_fetched']==2
for sort in ['smart','latest']:
 r=call('book_comments',book_id=ids[0],sort=sort,pages=2)
 s=r['page_summary']
 c=[b['comment_id'] for b in r['comments']]
 R[sort]=[s['pages_fetched'],len(c),len(set(c)),r.get('total'),r.get('score_count'),s['stop_reason']]
 assert len(c)==len(set(c)) and s['pages_fetched']==2
 if sort=='latest':assert r.get('total')==r.get('score_count')==None
fields=['title','score']
v=call('batch_book_detail',book_ids=[ids[0],ids[1],ids[0]],fields=fields)
R['indices']=[i['input_indices'] for i in v['items']]
R['matches']=[]
for i in v['items']:
 a=call('book_detail',book_id=i['book_id'],fields=fields)
 b=a.get('book',a)
 R['matches'].append(all(b[k]==i['book'][k] for k in fields))
print(json.dumps(R))
assert R['indices']==[[0,2],[1]] and R['matches']==[True,True]