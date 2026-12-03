"""Synthetic PDF verification only; no experimental data or device access."""
import hashlib
import sys
from pathlib import Path
import pymupdf
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/python'))
from verificar_paper_v36 import verificar


def make_pdf(tmp_path,pages,text):
    p=tmp_path/'synthetic.pdf';doc=pymupdf.open()
    for _ in range(pages):doc.new_page().insert_text((50,60),text)
    doc.save(p);doc.close();return p


def test_paper_verification_rejects_page_limit(tmp_path):
    p=make_pdf(tmp_path,5,'Synthetic')
    with pytest.raises(ValueError,match='4 páginas'):verificar(p,tmp_path/'render')
    assert not (tmp_path/'render').exists()


@pytest.mark.parametrize('text',['TODO','Texto provisional','Missing reference [?]'])
def test_paper_verification_rejects_unfinished_or_broken_text(tmp_path,text):
    p=make_pdf(tmp_path,1,text)
    with pytest.raises(ValueError,match='Codificación'):verificar(p,tmp_path/'render')


def test_paper_verification_requires_actual_citations_and_parameters(tmp_path):
    p=make_pdf(tmp_path,1,'0.100402 M7 133.93 REFERENCIAS')
    with pytest.raises(ValueError,match='No coincide'):verificar(p,tmp_path/'render')


def test_paper_verification_renders_without_changing_pdf(tmp_path):
    p=make_pdf(tmp_path,4,'0,100402 M7 133.93 REFERENCIAS [1] [2] [3] [4] Skogestad')
    digest=hashlib.sha256(p.read_bytes()).hexdigest()
    verificar(p,tmp_path/'render')
    assert hashlib.sha256(p.read_bytes()).hexdigest()==digest
    assert len(list((tmp_path/'render').glob('pagina_*.png')))==4
    assert 'Skogestad' in (tmp_path/'render/texto_extraido.txt').read_text()
