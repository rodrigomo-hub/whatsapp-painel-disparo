"""Imagens privadas persistidas no banco; IDs da Meta renovados antes do uso."""
import base64
import time
import uuid
from contextlib import closing
import requests
from fastapi import HTTPException


def migrar(c):
    cols={r['name'] for r in c.execute('PRAGMA table_info(numeros)')}
    for name in ('template_header','template_imagem'):
        if name not in cols: c.execute(f"ALTER TABLE numeros ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
    if 'imagem_padrao' not in cols:
        c.execute("ALTER TABLE numeros ADD COLUMN imagem_padrao INTEGER NOT NULL DEFAULT 0")
    c.execute('''CREATE TABLE IF NOT EXISTS imagens_template (
        id TEXT PRIMARY KEY, phone_id TEXT NOT NULL, dados BLOB NOT NULL,
        mime TEXT NOT NULL, media_id TEXT NOT NULL, enviado_em REAL NOT NULL)''')


def _nome_arquivo(mime):
    return {'image/png':'imagem.png','image/jpeg':'imagem.jpg','video/mp4':'video.mp4'}[mime]


def upload(numero, dados, mime):
    try:
        r=requests.post('https://graph.facebook.com/v21.0/'+requests.utils.quote(numero['phone_number_id'],safe='')+'/media',
            headers={'Authorization':'Bearer '+numero['access_token']},
            data={'messaging_product':'whatsapp','type':mime},
            files={'file':(_nome_arquivo(mime),dados,mime)},
            timeout=(5,30),allow_redirects=False)
        d=r.json()
        if r.status_code==200 and isinstance(d.get('id'),str) and d['id']:
            return d['id']
    except (requests.RequestException,ValueError,AttributeError): pass
    raise HTTPException(400,'Não foi possível enviar a mídia à Meta. Confira o arquivo, o token e as permissões; a configuração não foi salva.')


def salvar(get_db, numero, data_url, somente_local=False, header_esperado=''):
    if not isinstance(data_url,str) or len(data_url)>22_500_000:
        raise HTTPException(400,'Envie JPEG/PNG de até 5 MB ou vídeo MP4 de até 16 MB.')
    try:
        prefixo,conteudo=data_url.split(',',1)
        mime={'data:image/jpeg;base64':'image/jpeg','data:image/png;base64':'image/png','data:video/mp4;base64':'video/mp4'}[prefixo]
        dados=base64.b64decode(conteudo,validate=True)
        if not dados or len(dados)>(16_000_000 if mime=='video/mp4' else 5_000_000): raise ValueError()
        if mime=='image/png' and not dados.startswith(b'\x89PNG\r\n\x1a\n'): raise ValueError()
        if mime=='image/jpeg' and not dados.startswith(b'\xff\xd8\xff'): raise ValueError()
        if mime=='video/mp4' and (len(dados)<12 or dados[4:8]!=b'ftyp'): raise ValueError()
    except (ValueError,KeyError):
        raise HTTPException(400,'Arquivo inválido. Envie JPEG/PNG de até 5 MB ou vídeo MP4 de até 16 MB.')
    if header_esperado=='IMAGE' and not mime.startswith('image/'):
        raise HTTPException(400,'Este template exige uma imagem JPEG ou PNG.')
    if header_esperado=='VIDEO' and mime!='video/mp4':
        raise HTTPException(400,'Este template exige um vídeo MP4.')
    media="" if somente_local else upload(numero,dados,mime)
    chave=uuid.uuid4().hex
    with closing(get_db()) as c,c:
        c.execute('INSERT INTO imagens_template VALUES(?,?,?,?,?,?)',(chave,numero['phone_number_id'],dados,mime,media,time.time()))
    return chave


def reutilizar(get_db, numero, imagem_id, somente_local=False):
    """Clona a arte para o número de destino e cria a mídia própria na Meta.

    O media_id da Meta pertence ao Phone Number ID que fez o upload; portanto
    compartilhar apenas a chave local entre números faria o envio falhar.
    """
    with closing(get_db()) as c:
        origem=c.execute('SELECT dados,mime FROM imagens_template WHERE id=?',(imagem_id,)).fetchone()
    if not origem:
        raise HTTPException(400,'A imagem salva para reutilização não foi encontrada. Anexe o arquivo novamente.')
    media='' if somente_local else upload(numero,origem['dados'],origem['mime'])
    chave=uuid.uuid4().hex
    with closing(get_db()) as c,c:
        c.execute('INSERT INTO imagens_template VALUES(?,?,?,?,?,?)',(chave,numero['phone_number_id'],origem['dados'],origem['mime'],media,time.time()))
    return chave


def media_id(get_db,numero):
    with closing(get_db()) as c:
        row=c.execute('SELECT * FROM imagens_template WHERE id=? AND phone_id=?',(numero['template_imagem'],numero['phone_number_id'])).fetchone()
    if not row: raise HTTPException(400,'Anexe a mídia obrigatória deste template antes de disparar.')
    if row['media_id'] and time.time()-row['enviado_em']<20*86400: return row['media_id']
    media=upload(numero,row['dados'],row['mime'])
    with closing(get_db()) as c,c:
        c.execute('UPDATE imagens_template SET media_id=?,enviado_em=? WHERE id=?',(media,time.time(),row['id']))
    return media
