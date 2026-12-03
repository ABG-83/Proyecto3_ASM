"""Comprueba y renderiza el PDF local. No modifica las fuentes ni el PDF."""
import argparse
from pathlib import Path
import pymupdf


def verificar(pdf,carpeta):
    doc=pymupdf.open(pdf)
    if not 1<=len(doc)<=4:raise ValueError(f'Paper fuera del límite de 4 páginas: {len(doc)}')
    texto='\n'.join(p.get_text() for p in doc)
    if '?' in texto or '\ufffd' in texto or 'TODO' in texto or 'Texto provisional' in texto:
        raise ValueError('Codificación, referencias o contenido provisional por revisar')
    normalizado=''.join(texto.split()).replace(',','.')  # babel Spanish decimal comma
    if not all(s in normalizado for s in ('0.100402','M7','133.93','REFERENCIAS','[1]','[2]','[3]','[4]','Skogestad')):
        raise ValueError('No coincide con el paper de cierre esperado')
    carpeta.mkdir(parents=True,exist_ok=True)
    for i,p in enumerate(doc):
        p.get_pixmap(matrix=pymupdf.Matrix(1.5,1.5)).save(carpeta/f'pagina_{i+1}.png')
    (carpeta/'texto_extraido.txt').write_text(texto,encoding='utf-8')
    print(f'PDF comprobado y renderizado: {len(doc)} páginas. Revisión visual requerida tras cambios.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf',type=Path)
    parser.add_argument('--render',type=Path,required=True)
    args=parser.parse_args();verificar(args.pdf,args.render)
