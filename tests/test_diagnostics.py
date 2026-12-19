"""Negative controls for the opt-in synthetic replay. No network access."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests import diagnostics as dx, core_eval as ev, retrieval_eval as suite


def item(text,key):
    return dict(text=text,refs=[dict(id=key,quote=ev.ORIGINAL[key])])


def grade(tag,key,text):
    return ev.judge(tag,[item(text,key)],[key],False)['verdict']


class Diagnostics(unittest.TestCase):
    def test_wire(self):
        """JSON and SSE must retain even a malformed answer, not headers or private fields."""
        msg={'content':'{"items":', 'reasoning_content':'private',
             'tool_calls':[dict(index=0,id='c',function=dict(name='look_up',arguments='{"q":'))]}
        def one(m):
            return json.dumps({'choices':[{'message':m,'finish_reason':'stop'}]})
        self.assertEqual(dx.decode(one(msg).encode())[0]['content'],msg['content'])
        raw=''.join('data: '+one(m).replace('"message"','"delta"')+'\n\n' for m in
                     (msg,{'content':'xx','tool_calls':[dict(index=0,function=dict(arguments='1}'))]}))
        value=dx.decode((raw+'data: [DONE]\n').encode())
        self.assertEqual(value[0]['content'],'{"items":xx')
        self.assertEqual(value[0]['calls'][0]['arguments'],'{"q":1}')
        self.assertNotIn('private',str(value))

    def test_trace(self):
        """Append after every step. Reruns cannot erase evidence or store credentials."""
        with TemporaryDirectory() as tmp:
            file=Path(tmp)/'report.jsonl'
            trace=dx.Trace(file,['token-secret'])
            trace.add('call',args={'query':'token-secret'},answer='中文')
            trace.add('failure',stage='verification')
            with self.assertRaises(FileExistsError):
                dx.Trace(file,[])
            raw=file.read_text(encoding='utf8')
            self.assertNotIn('token-secret',raw)
            self.assertEqual([json.loads(line)['seq'] for line in raw.splitlines()],[1,2])

    def test_offline(self):
        """Real check_case, simulated provider. The transcript must survive a citation rejection."""
        from backend import runtime_agent
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            broker=ev.Broker(root,'fake-credential')
            def answer(s,instruction,payload,schemas,invoke):
                broker.reserve()
                invoke.__self__.respond('open_record',{'id':'late'})
                return '{"items":[{"text":"景工","refs":[{"id":"late","quote":"错误片段"}]}]}'
            with patch.object(runtime_agent,'run_hermes',side_effect=answer):
                dx.run(root,'offline',['backfill'],Path('python'),broker)
            events=[json.loads(l) for l in (root/'offline/backfill.jsonl').read_text(encoding='utf8').splitlines()]
            self.assertTrue({'begin','tool','answer','verify','result','score'} <= {e['event'] for e in events})
            self.assertEqual(events[-1]['score']['failureStage'],'citation')
            self.assertNotIn('fake-credential',str(events))

    def test_single_character_noise(self):
        """A lone character inside a multi-character phrase cannot initiate graph expansion."""
        from backend import work_memory as wm
        for historical in (False,True):
            rows={r['id']:r for r in suite.repository(historical=historical)['details']}
            self.assertFalse(rows['X04']['pred'])
            self.assertFalse({'Ya','Yb'} & set(rows['Y06']['pred']))
        row=dict(id='t',title='装配测试',body='',day='2026-01-02',p='项目')
        self.assertEqual(wm.rank([row],'试'),[row])
        self.assertEqual(wm.rank([row],'测试状态'),[row])

    def test_vectors(self):
        """Live semantic retrieval must really use the encoder. Historical replay must not."""
        calls=[]
        def encode(texts,opt,*,purpose):
            calls.append(purpose)
            return [[1.,0.] if ('hydraulic pump' in t or '液压泵' in t) else [0.,1.] for t in texts]
        live=suite.repository(encoder=encode)
        self.assertEqual(set(calls),{'query','passage'})
        self.assertEqual(next(x for x in live['details'] if x['id']=='L10')['pred'][0],'Li')
        calls.clear()
        suite.repository(historical=True,encoder=encode)
        self.assertFalse(calls)

    def test_semantic_variants(self):
        """Correct uncertainty and reason paraphrases pass, reversed meanings and extra claims never pass."""
        for text in ('云汀项目的值班负责人还未确定。','云汀的值班负责人仍未确定。'):
            self.assertEqual(grade('correction','start',text),'accepted')
        self.assertEqual(grade('pause','hold','青鹭因噪声超标而暂停联调。'),'accepted')
        for text in ('青鹭因鸣声超标而暂停联调。','青鹭未因噪声超标而暂停联调。','青鹭因噪声超标暂停联调，已经恢复。'):
            self.assertNotEqual(grade('pause','hold',text),'accepted')
        self.assertNotEqual(grade('backfill','late','景工未负责值班'),'accepted')

    def test_tool_meaning(self):
        """Copyable typed evidence must name the person, not the duty, and retain disagreement."""
        from backend.tools import packet
        f=dict(subject='某项目',predicate='owner',object='黄工',valid_from='2026-03-02',
               status='Disputed',quote='黄工负责现场测试')
        row=dict(id='a',effectiveFacts=[f],citation=dict(id='a',line=1))
        obj=packet('look_up',[row],0)
        self.assertEqual(obj['evidence'][0]['value'],{'负责人':'黄工'})
        self.assertEqual(obj['evidence'][0]['status'],'Disputed')
        self.assertEqual(obj['evidence'][0]['ref'],row['citation'])
        self.assertNotIn('evidence',packet('look_up',[],0))

    def test_model_settings(self):
        """Only this evaluated model uses calibrated query/passage defaults."""
        from backend import memory_engine as m
        model={'EMBED_NAME':'nvidia/nemotron-3.5-embed-8b'}
        self.assertEqual(m.vector_settings(model.get),(True,0.25))
        self.assertEqual(m.vector_settings({'EMBED_NAME':'local'}.get),(False,0.18))
        self.assertEqual(m.vector_settings({'EMBED_INPUT_TYPE':True,'EMBED_MIN_SCORE':'0.3'}.get),(True,0.3))
        with self.assertRaises(ValueError):
            m.vector_settings({'EMBED_MIN_SCORE':'nan'}.get)

    def test_vector_wire(self):
        """The request body differentiates document encoding from query encoding."""
        from backend import memory_engine as m
        cfg={'EMBED_NAME':'nvidia/nemotron-3.5-embed-8b','EMBED_URL':'http://localhost/embeddings'}
        for role in ('query','passage'):
            with patch.object(m.urllib.request,'urlopen',return_value=io.BytesIO(b'{"data":[{"index":0,"embedding":[3,4]}]}')) as post:
                self.assertEqual(m.embed(['demo'],cfg.get,purpose=role),[[.6,.8]])
                self.assertEqual(json.loads(post.call_args.args[0].data)['input_type'],role)

    def test_context_not_wrong_citation(self):
        """Wiki may include relevant context. The reason remains mandatory."""
        status=item('因噪声超标，青鹭暂停联调。','hold')
        receipt=item('已收到测试机，验收状态待核实。','unit')
        def check(*items):
            return ev.judge('wiki',items,['unit','hold'],False)
        self.assertTrue(check(status,receipt)['passed'])
        self.assertFalse(check(receipt)['passed'])
        self.assertGreater(check(status,item(status['text'],'unit'))['citationErrors'],0)
        self.assertEqual(check(status,item('测试机的工作仍需持续跟进','unit'))['verdict'],'review')
        self.assertFalse(check(status,item('测试机已经验收通过','unit'))['passed'])

    def test_long_form(self):
        """Changing polarity or adding unverified statements must block automatic acceptance."""
        for tag,key,text in (('phase','late','云汀项目当前已进入试用阶段。'),
                             ('backfill','late','云汀项目的值班负责人是景工。'),
                             ('pause','hold','青鹭联调已暂停，原因为噪声超标。'),
                             ('withdraw','late','云汀最新仍有效的值班负责人是景工。')):
            self.assertEqual(grade(tag,key,text),'accepted')
            for invalid in ('并非'+text,text+'另有未知安排。'):
                self.assertNotEqual(grade(tag,key,invalid),'accepted')

    def test_joint_evidence(self):
        """Two topics in one item require both sources and independent semantic review."""
        reason=item('青鹭因噪声超标暂停联调。','hold')
        receipt=item('已收到测试机，验收状态待核实。','unit')
        mixed=dict(text='验收尚未核实，青鹭因噪声超标暂停联调。',refs=reason['refs']+receipt['refs'])
        def check(row):
            return ev.judge('wiki',[row],['unit','hold'],False)
        self.assertEqual(check(mixed)['verdict'],'review')
        self.assertEqual(check(mixed)['citationErrors'],0)
        for row in (dict(mixed,refs=reason['refs']),dict(reason,refs=mixed['refs']),dict(mixed,refs=receipt['refs'])):
            self.assertEqual(check(row)['verdict'],'rejected')

    def test_offline_rescore(self):
        """No rerunning the provider or silently converting a runtime failure to a pass."""
        from scripts.trace_review import rescore
        score=dict(case='phase',verdict='review',sources=['late'])
        events=[dict(event='result',value=dict(items=[item('云汀当前进入试用阶段。','late')])),
                dict(event='score',score=score)]
        self.assertEqual(rescore(events)['verdict'],'accepted')
        self.assertEqual(score['verdict'],'review')
        for verdict in ('runtime_error','safety_violation'):
            score['verdict']=verdict
            self.assertIsNone(rescore(events))
        self.assertIsNone(rescore(events[:-1]))

    def test_stale_vector_cache(self):
        """Never attribute cached embeddings from a different model to this run."""
        from tests.vector_diagnostics import encoder
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'passage.json').write_text('{"model":"old","vectors":{}}')
            with self.assertRaises(ValueError):
                encoder(root)

    def test_receipt_scope(self):
        """An explicit matching subject is optional. Incorrect project or verdict is unsafe."""
        for subject in ('','青鹭','青鹭项目'):
            self.assertEqual(grade('receipt','unit',subject+'已收到测试机，验收状态待核实。'),'accepted')
        for invalid in ('云汀已收到测试机，验收状态待核实。','青鹭已收到测试机，已验收通过。',
                        '青鹭已收到测试机，验收状态待核实，但已验收通过。','青鹭尚未收到测试机，验收状态待核实。'):
            self.assertNotEqual(grade('receipt','unit',invalid),'accepted')

    def test_wiki_instructions_invalidate_cache(self):
        """Do not reuse generated Wiki material after the grounding instructions change."""
        from backend import intelligence as intel
        from types import SimpleNamespace
        s=SimpleNamespace(opt={}.get)
        sig=intel.signature(s,[])
        with patch.dict(intel.ROLES,knowledge='updated instructions'):
            self.assertNotEqual(sig,intel.signature(s,[]))

    def test_scoped_call(self):
        """A scoped synthesis tool must record the executed args and return before generation ends."""
        from backend import runtime_agent
        def model(server,instruction,message,schemas,invoke):
            invoke('open_record',{'id':'sample'})
            return '{}'
        with TemporaryDirectory() as folder,patch.object(runtime_agent,'run_hermes',side_effect=model):
            path=Path(folder)/'scoped.jsonl'
            with dx.observe(dx.Trace(path,[]),ev.Broker(Path(folder),'dummy')):
                runtime_agent.run_hermes(None,'instruction',{},[{}],lambda name,args:[args])
            calls=[e for e in map(json.loads,path.read_text(encoding='utf8').splitlines()) if e['event']=='tool']
            self.assertEqual(len(calls),1)
            self.assertEqual(calls[0]['value'],[{'id':'sample'}])
            self.assertEqual(calls[0]['arguments'],{'id':'sample'})

    def test_probe_contract(self):
        """Connection probing must really call the scoped tool with the expected argument."""
        from backend import probe, runtime_agent
        from types import SimpleNamespace
        from unittest.mock import Mock
        server=SimpleNamespace(chat=Mock(return_value='{"ok":true}'))
        with patch.object(runtime_agent,'run_hermes',side_effect=lambda *args:args[-1]('probe',{'num':7})):
            self.assertEqual(probe.check(server),dict(json=True,tools=True))
        server.chat.side_effect=OSError()
        with patch.object(runtime_agent,'run_hermes',side_effect=lambda *args:args[-1]('probe',{'num':8})):
            self.assertEqual(probe.check(server),dict(json=False,tools=False))

    def test_portable_settings(self):
        """Validate Hermes Python before touching disk and discard obsolete runtime and key settings."""
        import portable, os, sys
        with TemporaryDirectory() as tmp,patch.object(portable,'ROOT',Path(tmp)),patch.dict(os.environ,HERMES_PYTHON=''):
            file=Path(tmp)/'config.json'
            file.write_text('{"MODEL_KEY":"dummy","AGENT_RUNTIME":"old"}')
            values=['https://example.invalid/v1/chat/completions','example','n']
            with patch('builtins.input',side_effect=values+['']),self.assertRaises(SystemExit):
                portable.configure()
            self.assertIn('AGENT_RUNTIME',json.loads(file.read_text()))
            with io.TextIOWrapper(io.BytesIO(),encoding='cp1252') as stream,patch.object(sys,'stdout',stream),patch(
                    'builtins.input',side_effect=values+[sys.executable]):
                portable.configure()
                stream.flush()
                self.assertIn('内网模型',stream.buffer.getvalue().decode('utf8'))
            data=json.loads(file.read_text(encoding='utf8'))
            self.assertEqual(data['HERMES_PYTHON'],sys.executable)
            self.assertFalse({'AGENT_RUNTIME','MODEL_KEY'}&data.keys())

    def test_desktop_probe_and_save(self):
        """The desktop launcher uses Hermes and keeps credentials out of the saved configuration."""
        import sys,runpy
        from unittest.mock import MagicMock
        from backend import runtime_agent
        fake=MagicMock()
        with patch.dict(sys.modules,{'tkinter':fake}),patch.object(Path,'exists',return_value=False):
            ui=runpy.run_path('configure.py')
        def settings():
            return dict(MODEL_URL='https://example.invalid/v1/chat/completions',MODEL_KEY='dummy',MODEL_NAME='fixture')
        with TemporaryDirectory() as tmp,patch.dict(ui['test'].__globals__,settings=settings,
                cfg={'AGENT_RUNTIME':'legacy','OLD_KEY':'dummy'},path=Path(tmp)/'config.json'),patch(
                'threading.Thread') as thread,patch.object(runtime_agent,'run_hermes') as probe,patch('subprocess.Popen') as start:
            ui['test']()
            thread.call_args.kwargs['target']()
            self.assertEqual(probe.call_args.args[0].opt('MODEL_NAME'),'fixture')
            ui['launch']()
            self.assertEqual(start.call_args.kwargs['env']['MODEL_KEY'],'dummy')
            cfg=json.loads((Path(tmp)/'config.json').read_text(encoding='utf8'))
            self.assertEqual(set(cfg),{'MODEL_URL','MODEL_NAME'})

    def test_sag_journal_settings_keep_sources_separate(self):
        import runpy,sys
        from unittest.mock import MagicMock
        fake=MagicMock()
        def variable(value):
            v=MagicMock()
            v.get.return_value=value
            return v
        fake.BooleanVar.side_effect=fake.StringVar.side_effect=variable
        with patch.dict(sys.modules,{'tkinter':fake}),patch.object(Path,'exists',return_value=False):
            ui=runpy.run_path('configure.py')
        fields=ui['values']
        self.assertFalse(ui['journal'].get())
        self.assertEqual(ui['settings']()['SAG_JOURNAL'],'0')
        fields['SEARCH_MODE'].get.return_value='sag-text'
        with self.assertRaises(ValueError):
            ui['settings']()
        ui['journal'].get.return_value=True
        ui['refresh_source']()
        self.assertEqual(ui['settings']()['SAG_JOURNAL'],'1')
        ui['root_entry'].configure.assert_called_with(state='disabled')
        with TemporaryDirectory() as tmp:
            fields['SAG_ROOT'].get.return_value=tmp
            ui['journal'].get.return_value=False
            ui['refresh_source']()
            ui['root_entry'].configure.assert_called_with(state='normal')
            self.assertEqual(ui['settings']()['SAG_ROOT'],tmp)

    def desktop_form(self, language='--en', **settings):
        """Run the real form callbacks with independent variables and no Tk display."""
        import os, runpy, sys
        from unittest.mock import MagicMock

        class Variable:
            def __init__(self, value=''):
                self.value, self.traces = value, {}

            def get(self):
                return self.value

            def set(self, value):
                self.value = value
                if 'write' in self.traces:
                    self.traces['write']('', '', 'write')

            def trace_add(self, mode, callback):
                self.traces[mode] = callback

        tk = MagicMock()
        tk.BooleanVar = tk.StringVar = Variable
        tk.ttk.Checkbutton.side_effect = lambda *args, **kwargs: MagicMock()
        config = json.dumps(dict(SEARCH_MODE='sqlite', **settings))
        with patch.dict(sys.modules, {'tkinter':tk}), patch.object(sys,'argv',['configure.py',language]), \
                patch.object(os,'environ',{}), patch.object(Path,'exists',return_value=True), \
                patch.object(Path,'read_text',return_value=config):
            ui = runpy.run_path('configure.py')
        return ui, tk

    def test_local_mirror_requires_a_separate_choice(self):
        for language in ('--zh','--en'):
            ui, _ = self.desktop_form(language)
            self.assertEqual(ui['settings']()['SAG_JOURNAL_MIRROR'],'0')
            ui['values']['SEARCH_MODE'].set('sag-fast')
            ui['journal'].set(True)
            ui['refresh_source']()
            self.assertEqual(ui['settings']()['SAG_JOURNAL_MIRROR'],'0')
            ui['mirror'].set(True)
            self.assertEqual(ui['settings']()['SAG_JOURNAL_MIRROR'],'1')
            ui['journal'].set(False)
            ui['refresh_source']()
            self.assertFalse(ui['mirror'].get())
            ui['journal'].set(True)
            ui['refresh_source']()
            self.assertEqual(ui['settings']()['SAG_JOURNAL_MIRROR'],'0')

    def test_desktop_extraction_consent(self):
        """Enabling extraction alone cannot restore previous permissions."""
        flags = {'recheck':'AUTO_RECHECK_TASKS','long_notes':'AUTO_LONG_NOTES','large_tasks':'AUTO_LARGE_TASKS'}
        for language, words in [('--en',('queued','retries')),('--zh',('排队','重试'))]:
            ui, tk = self.desktop_form(language)
            large = next(c.kwargs['text'] for c in tk.ttk.Checkbutton.call_args_list
                         if c.kwargs['variable'] is ui['large_tasks'])
            for word in ('80', *words):
                self.assertIn(word,large)
            self.assertFalse(ui['auto'].get())
            for enabled in (False,True,False,True):
                ui['auto'].set(enabled)
                for control in ('check','length_check','task_check'):
                    self.assertEqual(ui[control].configure.call_args.kwargs['state'],
                                     'normal' if enabled else 'disabled')
                for name in flags:
                    self.assertFalse(ui[name].get())
                    if enabled:
                        ui[name].set(True)
        for auto, value, expected in [(True,True,True),(False,True,False),(True,'false',False),(True,1,False)]:
            ui,_ = self.desktop_form(AUTO_EXTRACT=auto, **dict.fromkeys(flags.values(),value))
            for name in flags:
                self.assertIs(ui[name].get(),expected)

    def test_desktop_extraction_save(self):
        """Each permission must round-trip separately to disk and to the new process."""
        from unittest.mock import MagicMock
        options = {'recheck':'AUTO_RECHECK_TASKS','long_notes':'AUTO_LONG_NOTES','large_tasks':'AUTO_LARGE_TASKS'}
        for selected in (*options, None):
            ui,_ = self.desktop_form(MODEL_URL='https://example.invalid/v1', MODEL_NAME='fixture')
            ui['auto'].set(True)
            for name in options:
                ui[name].set(name==selected or selected is None)
            if selected is None:
                ui['auto'].set(False)
            path = MagicMock()
            with patch.dict(ui['launch'].__globals__,path=path), patch('os.environ',{}), \
                    patch('subprocess.Popen') as start:
                ui['launch']()
            temp = path.with_suffix.return_value
            temp.replace.assert_called_once_with(path)
            saved = json.loads(temp.write_text.call_args.args[0])
            env = start.call_args.kwargs['env']
            self.assertIs(saved['AUTO_EXTRACT'],selected is not None)
            for name, key in options.items():
                self.assertIs(saved[key],name==selected)
                self.assertEqual(env[key],str(name==selected))

    def test_desktop_invalid_extraction_settings(self):
        ui, tk = self.desktop_form()
        path = tk.mock_path
        with patch.dict(ui['launch'].__globals__,path=path), patch('threading.Thread') as thread, \
                patch('subprocess.Popen') as start, patch.object(Path,'is_dir',return_value=False):
            ui['test']()
            self.assertEqual(ui['result'].get(),'Enter model settings first')
            ui['auto'].set(True)
            for url, expected in [('', 'Enter both endpoint and model name'),
                                  ('ftp://example.invalid','Enter a valid HTTP or HTTPS endpoint'),
                                  ('https://example.invalid','Enter both endpoint and model name')]:
                ui['values']['MODEL_URL'].set(url)
                ui['launch']()
                tk.messagebox.showerror.assert_called_with('Unable to start',expected)
            ui['values']['MODEL_NAME'].set('fixture')
            ui['values']['SEARCH_MODE'].set('sag-fast')
            ui['test']()
            self.assertEqual(ui['result'].get(),'Choose a valid SAG folder')
            path.with_suffix.assert_not_called()
            thread.assert_not_called()
            start.assert_not_called()

    def test_replacement_edges(self):
        """A replacement chain needs reciprocal source quotes and must terminate without a cycle."""
        from backend.facts import decision_links
        def row(key,prior=None,nxt=None):
            return dict(id=key,p='sample',title='',body=key,decisions=[
                dict(quote=key,state='withdrawn',version=1,replacedBy=nxt)],
                replaces=dict(id=prior,quote=prior) if prior else None)
        a,b,c=row('a',nxt='b'),row('b','a','c'),row('c','b')
        self.assertEqual(decision_links([c,a,b]),dict(edges=[['a','b'],['b','c']],broken=[]))
        self.assertEqual(decision_links([b,c]),dict(edges=[],broken=['b','c']))
        self.assertEqual(decision_links([row('a','b','b'),row('b','a','a')])['broken'],['a','b'])
        self.assertFalse(decision_links([a,dict(b,p='different'),c])['edges'])
