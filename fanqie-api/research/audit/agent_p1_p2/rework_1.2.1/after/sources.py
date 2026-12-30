"""正式包 MCP 合同复验。按六种来源对照实际返回键与两种导出结果。"""
from pathlib import Path
import os,sys,json,csv,uuid
folder=Path.cwd().resolve()
assert (folder/'mcp/fanqie_mcp.py').is_file()
scratch=folder.parent/('probe-all-'+uuid.uuid4().hex)/"合集，O'Neil；(甲)"/'PRIVATE_EXAMPLE'
for k in ['EXPORT','JOB','DOWNLOAD','BOOKSHELF']:os.environ['FANQIE_'+k+'_DIR']=str(scratch/k)
sys.path.insert(0,str(folder/'mcp'))
import fanqie_mcp as m
R={}
def call(n,**kw):
 r=m._handle_tools_call({'name':n,'arguments':kw})
 assert 'PRIVATE_EXAMPLE' not in str(r)
 if r.get('isError'):return {'error':True}
 return json.loads(r['content'][0]['text'])
class Fake:
 def __init__(self):self.n=0
 def search_suggest(self,q):
  self.n+=1
  return dict(suggestions=[{'name':'合成'}])
 def __getattr__(self,method):
  def respond(*aa,**kk):
   self.n+=1
   return dict(books=[dict(book_id='0001234567890123456',title='合成/保留',word_count=12345,word_count_text='12345',read_count='6789',read_count_text='6789',author='甲/乙',category='类别/分组',score=0)],has_more=False)
  return respond
fake=Fake()
m._DEVICE_CLIENT=fake
opts={'mode':'suggest','query':'合成'}
R['suggest']=[]
for extra in [{},{'pages':1},{'pages':2}]:
 n=fake.n
 r=call('search',**opts,**extra)
 R['suggest'].append([extra,r.get('error',False),fake.n-n])
for name,args in [('app_rank',dict(rank='app_recommend')),('web_rank',dict(category='1')),('app_category_books',dict(category='1')),('web_category_books',dict(category='1')),('recommend',dict(source='book',book_id='100001')),('search',dict(query='合成'))]:
 for mode in ['brief','full']:
  r=call(name,**args,detail=mode,prepare_export=True)
  b=r['books'][0]
  key=name+'_'+mode
  R[key]={}
  n=fake.n
  for fmt in ('json','csv'):
   f=key+'.'+fmt
   rec=call('export_books',snapshot_id=r['export_snapshot']['snapshot_id'],format=fmt,filename=f)
   p=scratch/'EXPORT'/f
   assert p.stat().st_size==rec['bytes'] and n==fake.n
   with p.open(encoding='utf-8-sig',newline='') as file:
    row=(json.load(file) if fmt=='json' else list(csv.DictReader(file)))[0]
   R[key][fmt]=[k for k,v in row.items() if k not in b and k not in ('source','observed_at') and v not in (None,'')]
   assert row['title']==b['title'] and row['author']==b['author'] and row['category']==b['category']
   assert call('export_books',snapshot_id=r['export_snapshot']['snapshot_id'],format=fmt,filename=f).get('error')
R['private_path_absent']=True
print(json.dumps(R))
