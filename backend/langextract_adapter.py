"""Optional Google LangExtract adapter. Use only Workstrand's configured transport."""
import json
from .grounding import RULES, EXAMPLE


def library():
    try:
        import langextract as lx
        from langextract.core import base_model, types
    except ImportError as exc:
        raise RuntimeError('Install requirements-langextract.txt for this engine') from exc
    return lx, base_model.BaseLanguageModel, types.ScoredOutput


def extract(s, data, history):
    lx, base, output = library()
    draft = data['draft']
    context = s.dump(dict(projects=data['projects'], selected=data['selected'], history=history))
    example = lx.data.ExampleData(text=EXAMPLE['text'], extractions=[
        lx.data.Extraction(extraction_class='event', extraction_text=EXAMPLE['text'],
                           attributes={k:v for k,v in EXAMPLE.items() if k!='text'})])

    class JournalModel(base):
        called = False

        def infer(self, batch_prompts, **kwargs):
            if self.called or len(batch_prompts)!=1:
                raise ValueError('Expected exactly one journal chunk')
            self.called = True
            message = s.chat(RULES, batch_prompts[0])
            # Use the same strict duplicate-key parser as the native extractor.
            obj = s.task_judgment.response(message)
            entries = obj.get('extractions')
            if (not isinstance(entries,list) or not 1 <= len(entries) <= 12
                    or any(not isinstance(x,dict) or set(x)!={'event','event_attributes'}
                           or not isinstance(x['event'],str) or not isinstance(x['event_attributes'],dict)
                           for x in entries)):
                raise ValueError('Invalid LangExtract envelope')
            yield [output(score=1.0, output=json.dumps(obj, ensure_ascii=False))]

    try:
        doc = lx.extract(text_or_documents=draft, model=JournalModel(),
                         prompt_description='Extract each entire event and its attributes. '
                         'Use the example format. Include punctuation. Return JSON only.',
                         examples=[example], additional_context=context,
                         fetch_urls=False, max_char_buffer=32000, show_progress=False,
                         extraction_passes=1, max_workers=1, batch_length=1,
                         use_schema_constraints=False, fence_output=False,
                         resolver_params={'enable_fuzzy_alignment':False,'suppress_parse_errors':False})
    except (ValueError, RuntimeError, OSError):
        raise
    except Exception as exc:
        raise ValueError('Cannot resolve extraction') from exc
    parts, end = [], 0
    for item in doc.extractions or ():
        where = item.char_interval
        if (item.extraction_class!='event' or not where or where.start_pos is None or where.end_pos is None
                or where.start_pos<end or draft[end:where.start_pos].strip()
                or draft[where.start_pos:where.end_pos]!=item.extraction_text):
            raise ValueError('Unaligned event')
        parts.append(dict(item.attributes or {}, text=item.extraction_text))
        end = where.end_pos
    return parts
