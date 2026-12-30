from pathlib import Path
import os,sys,json,time,uuid
folder=Path.cwd().resolve()
assert (folder/'mcp/fanqie_mcp.py').is_file()
scratch=folder.parent/('read-'+uuid.uuid4().hex)
for k in ['EXPORT','JOB','DOWNLOAD','BOOKSHELF']:os.environ['FANQIE_'+k+'_DIR']=str(scratch/k)
sys.path.insert(0,str(folder/'mcp'))
import fanqie_mcp as m
R={}
class Fake:
    def __init__(self):self.n=0
    def __getattr__(self,n):
        def answer(*a,**kw):
            self.n+=1
            return dict(books=[dict(book_id='100001',title='合成')],has_more=True,next_offset=30,session_id=token)
        return answer
fake=Fake()
m._DEVICE_CLIENT=fake
for token in [None,'synthetic']:
    for name,kw in [('app_rank',dict(rank='app_recommend')),('app_category_books',dict(category='1')),('recommend',dict(source='book',book_id='100001'))]:
        def call(args):
            r=m._handle_tools_call({'name':name,'arguments':args})
            if r.get('isError'):return {'error':r['content'][0]['text'][:100]}
            return json.loads(r['content'][0]['text'])
        s=call(dict(**kw,prepare_export=True))['page_summary']
        p=s.get('resume')
        fields=next(i['inputSchema']['properties'] for i in m.TOOLS if i['name']==name)
        n=fake.n
        r=call(p) if p else {}
        R[name+('_valid' if token else '_absent')]=dict(stop=s['stop_reason'],partial=s['partial'],resume_present=bool(p),null_args=[k for k,v in (p or {}).items() if v is None and 'null' not in str(fields[k])],error=r.get('error'),replay_requests=fake.n-n)
print(json.dumps(R,ensure_ascii=False))