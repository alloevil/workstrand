"""Offline smoke test. No user data, model access or SAG installation required."""
import json, tempfile, threading, time, unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch, Mock
import server as s

@contextmanager
def extraction_worker():
    # Join before the temporary database and mocked model leave scope.
    stop = threading.Event()
    with patch.object(s, 'SIGNAL', threading.Event()):
        s.setup()
        thread = threading.Thread(target=s.worker, args=(stop,), daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            s.SIGNAL.set()
            thread.join(timeout=5)
            if thread.is_alive():
                raise AssertionError('Extraction worker did not stop')


def wait_result():
    for _ in range(100):
        with s.db() as c:
            result=s.state(c)
            if not result['pending']:
                return result
        time.sleep(.02)
    raise AssertionError('timed out')

class Test(unittest.TestCase):
    def test_local(self):
        sample=dict(id='test',title='内容评审',body='待办：补齐样本。',day='2026-12-08',time='10:00',p='FAQ',wiki=False)
        reply=json.dumps(dict(summary='需补样本',todo=['补齐样本','凭空猜测']))
        with tempfile.TemporaryDirectory() as root, patch.object(s, 'DATA', Path(root)), \
             patch.object(s, 'AUTO', True), patch.object(s, 'chat', side_effect=[reply, TimeoutError(), reply]), \
             extraction_worker():
            a=s.update(dict(rows=[sample],rev=0))
            self.assertEqual(a['pending'],1)
            self.assertIsNone(s.update(dict(rows=[],rev=0)))
            a=wait_result()
            self.assertEqual(a['rows'][0]['knowledge']['todo'],['补齐样本'])
            a['rows'][0]['closed']=['补齐样本']
            a=s.update(a)
            self.assertEqual(a['pending'],0)
            a['rows'][0]['body']+='决定先评审。'
            a=s.update(a)
            self.assertNotIn('knowledge',a['rows'][0])
            a=wait_result()
            self.assertEqual(a['failed'],1)
            s.update(a,retry=True)
            a=wait_result()
            self.assertEqual(a['failed'],0)
            self.assertEqual(a['rows'][0]['closed'],['补齐样本'])
            self.assertEqual(a['rows'][0]['knowledge']['summary'],'需补样本')
            with s.db() as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM backups').fetchone()[0],2)
    def test_structured_review(self):
        from workstrand import analyze
        row=dict(id='note',title='联络',body='清单交由蓝鲸周五捎来',day='2026-12-07',time='09:00',p='Pilot')
        frame=dict(quote=row['body'],mode='promise',actor='蓝鲸',topic='清单',date='周五')
        def extract(candidate):
            with patch.object(s,'chat',return_value=json.dumps(dict(summary='联络',candidate=candidate,todo=['清单']))):
                return s.extract(row)
        for change in [dict(actor='别家'),dict(date='周六'),dict(topic='蓝鲸'),dict(mode='completed'),
                       dict(quote='清单'),dict(actor=[]),dict(mode={}),dict(done=True)]:
            self.assertNotIn('candidate',extract(dict(frame,**change)))
        row['knowledge']=extract(frame)
        self.assertEqual(row['knowledge']['candidate'],frame)
        def tasks(**updates):
            return analyze([dict(row,**updates)],'Pilot','2026-12-09')['tasks']
        self.assertEqual(tasks(),[])
        review=dict(project='Pilot',day=row['day'],version=1,candidate=frame,accepted=True)
        row['interpretation']=review
        self.assertEqual(tasks()[0]['when'],'2026-12-11')
        self.assertEqual(tasks()[0]['origin'],'user')
        self.assertEqual(tasks(versions=[{}]),[])
        self.assertEqual(tasks(interpretation=dict(review,accepted=False)),[])
        self.assertEqual(tasks(body='内容已修订'),[])

    def test_sag(self):
        with patch.object(s.shutil,'which',return_value='sag.exe'),patch.object(s.subprocess,'run',return_value=Mock(returncode=0,stdout='FAQ')) as run:
            for mode in ['sag-text','sag-fast','sag-deep']:
                with patch.object(s,'MODE',mode):
                    self.assertEqual(s.sag('文章'),'FAQ')
                    self.assertEqual('-F' in run.call_args.args[0],mode=='sag-text')
                    self.assertEqual('-c' in run.call_args.args[0],mode=='sag-text')
                    self.assertEqual('--fast' in run.call_args.args[0],mode=='sag-fast')
    def test_api_format(self):
        fake=Mock()
        fake.read.return_value=b'{"choices":[{"message":{"content":"OK"}}]}'
        with patch.object(s,'opt',return_value='http://127.0.0.1/v1/chat/completions'),patch.object(s.urllib.request,'urlopen') as url:
            url.return_value.__enter__.return_value=fake
            self.assertEqual(s.chat('prompt','test'),'OK')
            self.assertEqual(json.loads(url.call_args.args[0].data)['messages'][1]['content'],'test')
    def test_synthesis(self):
        sample=dict(id='a',title='文章',body='准确率为90%',day='2026-12-09',p='FAQ',wiki=False)
        other=dict(sample,id='b',body='其他项目资料')
        ref=dict(id='a',quote='准确率为90%')
        items=[dict(text='正确',refs=[ref]),dict(text='无效',refs=[dict(id='a',quote='98%')]),
               dict(text='越界',refs=[ref,dict(id='b',quote=other['body'])])]
        with tempfile.TemporaryDirectory() as root,patch.object(s,'DATA',Path(root)),patch.object(s,'AUTO',False),patch.object(s,'chat',return_value=json.dumps(dict(items=items))) as chat:
            s.setup()
            s.update(dict(rows=[sample,other],rev=0))
            d=dict(ids=['a'],mode='topic',rev=1)
            self.assertEqual(s.synthesis(d),dict(items=items[:1],omitted=2,batches=1))
            self.assertNotIn(other['body'],chat.call_args.args[1])
            self.assertIsNone(s.synthesis(dict(d,rev=0)))
            self.assertEqual(chat.call_count,1)
if __name__=='__main__':
    unittest.main()
