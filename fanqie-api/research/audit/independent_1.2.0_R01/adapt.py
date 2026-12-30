from pathlib import Path as P
import sys
import tempfile,runpy,uuid
def mkdtemp(suffix=None,prefix=None,dir=None):
 path=P(dir or tempfile.gettempdir())/((prefix if prefix is not None else 'tmp')+uuid.uuid4().hex[:12]+(suffix or ''))
 path.mkdir()
 return str(path.resolve())
tempfile.mkdtemp=mkdtemp
sys.argv=sys.argv[1:]
sys.path.insert(0,str(P.cwd()))
runpy.run_path(sys.argv[0],run_name='__main__')