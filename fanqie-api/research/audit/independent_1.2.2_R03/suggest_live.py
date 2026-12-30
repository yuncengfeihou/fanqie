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
client=m.get_client()
get=client._app_get
requests=[]
def observed(route,params):
 requests.append((route,params.copy()))
 return get(route,params)
client._app_get=observed
values=[call('search',query='合成',mode='suggest',**x) for x in [{},{'pages':1},{'prepare_export':False},{}]]
assert requests==[('/reading/bookapi/search/suggest/v/',{'q':'合成'})]*4
assert all(sorted(v)==sorted(values[0]) and 'export_snapshot' not in v and isinstance(v['suggestions'],list) and len(v['suggestions'])==v['count'] for v in values)
diff=set()
for v in values[1:]:
 for a,b in zip(values[0]['suggestions'],v['suggestions']):
  diff.update(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
print(json.dumps(dict(query='合成',requests=len(requests),same_route_params=True,valid_contract=True,counts=[v['count'] for v in values],differing_fields=sorted(diff),identical_input_dynamic=values[0]!=values[-1])))