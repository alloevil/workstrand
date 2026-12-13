import io,base64,zipfile
def extract_text(d):
    kind=d['ext']
    raw=base64.b64decode(d['data'],validate=True)
    if len(raw)>5*1024*1024:
        raise ValueError()
    f=io.BytesIO(raw)
    if kind in ('docx','xlsx'):
        with zipfile.ZipFile(f) as z:
            if sum(x.file_size for x in z.infolist())>25*1024*1024:
                raise ValueError()
        f.seek(0)
    if kind=='docx':
        from docx import Document
        doc=Document(f)
        lines=[p.text for p in doc.paragraphs]
        lines.extend(' | '.join(c.text for c in row.cells) for t in doc.tables for row in t.rows)
    elif kind=='xlsx':
        from openpyxl import load_workbook
        book=load_workbook(f,read_only=True,data_only=True,keep_links=False)
        lines=[]
        for sh in book:
            if (sh.max_row or 0)>5000 or (sh.max_column or 0)>100:
                raise ValueError()
            lines.append(sh.title)
            for i,row in enumerate(sh.values):
                if i>=5000 or len(row)>100:
                    raise ValueError()
                lines.append(' | '.join('' if c is None else str(c) for c in row))
        book.close()
    elif kind=='pdf':
        from pypdf import PdfReader
        reader=PdfReader(f)
        if len(reader.pages)>100:
            raise ValueError()
        lines=[p.extract_text() or '' for p in reader.pages]
    else:
        raise ValueError()
    text='\n'.join(lines).strip()
    if not text or len(text)>200000:
        raise ValueError()
    return {'text':text}
