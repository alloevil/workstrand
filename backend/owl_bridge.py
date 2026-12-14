"""Run the optional HermiT OWL 2 DL reasoner on one project snapshot, locally."""
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from backend import memory_engine as mem

gate=threading.BoundedSemaphore(1)
ID=r'<urn:workstrand:[cpn][0-9a-f]+>'

def installation(s):
    home=s.opt('OWL_HERMIT_DIR')
    if not home:
        spec=importlib.util.find_spec('owlready2')
        if spec and spec.origin:
            home=str(Path(spec.origin).parent/'hermit')
    java=shutil.which(s.opt('OWL_JAVA') or 'java')
    if not java or not home or not (Path(home)/'HermiT.jar').is_file():
        return None
    return java,Path(home).resolve()

def render(facts):
    if not isinstance(facts,list) or not 1<=len(facts)<=2000:
        raise ValueError('snapshot size')
    names={}
    axioms=set()
    def term(k,text):
        code='<urn:workstrand:'+k+text.encode().hex()+'>'
        if code not in names:
            axioms.add('Declaration('+dict(c='Class',p='ObjectProperty',n='NamedIndividual')[k]+'('+code+'))')
            names[code]=text
        return code
    templates={
        'type':('ClassAssertion','cn',True),'sub':('SubClassOf','cc',False),
        'disjoint':('DisjointClasses','cc',False),'inverse':('InverseObjectProperties','pp',False),
        'domain':('ObjectPropertyDomain','pc',False),'range':('ObjectPropertyRange','pc',False),
        'same':('SameIndividual','nn',False),'different':('DifferentIndividuals','nn',False),
        'equivalent':('EquivalentClasses','cc',False)}
    for row in facts:
        if not isinstance(row,list) or len(row)!=4 or not all(isinstance(t,str) and 0<len(t)<=100 for t in row):
            raise ValueError('fact')
        kind,a,b,c=row
        if kind=='triple':
            axiom='ObjectPropertyAssertion(%s %s %s)'%(term('p',b),term('n',a),term('n',c))
        elif kind=='chain':
            axiom='SubObjectPropertyOf(ObjectPropertyChain(%s %s) %s)'%(term('p',a),term('p',b),term('p',c))
        else:
            name,types,reverse=templates[kind]
            x,y=(c,a) if reverse else (a,c)
            axiom='%s(%s %s)'%(name,term(types[0],x),term(types[1],y))
        axioms.add(axiom)
    return '\n'.join(sorted(axioms)),names

def reason(s,d):
    engine=installation(s)
    if not engine:
        return dict(status='missing')
    if not gate.acquire(blocking=False):
        return dict(status='busy')
    try:
        java,home=engine
        axioms,names=render(d['facts'])
        schema=''
        # Trusted local configuration only. The client has no file or import selector.
        if s.opt('OWL_SCHEMA') and s.opt('OWL_PROJECT') and d['project']==s.opt('OWL_PROJECT'):
            schema=Path(s.opt('OWL_SCHEMA')).read_text(encoding='utf-8-sig')
            if re.search(r'(?i)\b(?:Import|Ontology|Prefix)\s*\(',schema) or len(schema)>300000:
                raise ValueError('schema')
        ontology='Ontology(<urn:workstrand:snapshot>\n'+axioms+'\n'+schema+'\n)'
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'snapshot.ofn'
            path.write_text(ontology,encoding='utf8')
            cmd=[java,'-Xmx640m','-cp',os.pathsep.join([str(home),str(home/'HermiT.jar')]),
                 'org.semanticweb.HermiT.cli.CommandLine','-k','-c','-I','-Y',path.resolve().as_uri()]
            run=subprocess.run(cmd,cwd=tmp,timeout=50,capture_output=True,encoding='utf8',errors='replace')
        common=dict(engine='HermiT',digest=mem.digest(ontology),schema=bool(schema))
        if run.returncode:
            return dict(status='inconsistent' if 'InconsistentOntologyException' in run.stderr else 'invalid',**common)
        if 'is satisfiable.' not in run.stdout:
            return dict(status='invalid',**common)
        facts=set()
        supers={}
        for line in run.stdout.splitlines():
            codes=re.findall(ID,line)
            if line.startswith('Type(') and len(codes)==2:
                facts.add((codes[0],'type',codes[1]))
            if line.startswith('SubClassOf(') and len(codes)==2:
                supers.setdefault(codes[0],set()).add(codes[1])
            if line.startswith('EquivalentClasses('):
                for code in codes:
                    supers.setdefault(code,set()).update(set(codes)-{code})
            if '(known instances:' in line and line.startswith('<urn:workstrand:p'):
                for a,b in re.findall(r'\(('+ID+r'),\s*('+ID+r')\)',line.split('|')[0]):
                    facts.add((a,codes[0],b))
        queue=[(a,c) for a,b,c in facts if b=='type']
        while queue:
            a,c=queue.pop()
            for parent in supers.get(c,()):
                if (a,'type',parent) not in facts:
                    facts.add((a,'type',parent))
                    queue.append((a,parent))
        def label(v):
            if v=='type':
                return 'rdf:type'
            try:
                return names.get(v) or bytes.fromhex(v.split(':')[-1][1:-1]).decode()
            except (ValueError,UnicodeDecodeError):
                return v
        return dict(status='consistent',facts=[[label(k) for k in row] for row in sorted(facts)],**common)
    except subprocess.TimeoutExpired:
        return dict(status='timeout')
    except (KeyError,OSError,ValueError):
        return dict(status='invalid')
    finally:
        gate.release()
