"""Chamados internos do painel, isolados por instalação."""
from contextlib import closing
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import HTTPException

TZ=ZoneInfo('America/Sao_Paulo')
STATUS={'aberto','em_analise','aguardando_resposta','resolvido'}

def agora(): return datetime.now(TZ).isoformat()

def migrar(c):
    c.execute('''CREATE TABLE IF NOT EXISTS suporte_chamados(
        id INTEGER PRIMARY KEY AUTOINCREMENT, assunto TEXT NOT NULL, descricao TEXT NOT NULL,
        referencia TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'aberto',
        criado_em TEXT NOT NULL, atualizado_em TEXT NOT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS suporte_mensagens(
        id INTEGER PRIMARY KEY AUTOINCREMENT, chamado_id INTEGER NOT NULL, autor TEXT NOT NULL,
        texto TEXT NOT NULL, criado_em TEXT NOT NULL,
        FOREIGN KEY(chamado_id) REFERENCES suporte_chamados(id))''')
    c.execute('CREATE INDEX IF NOT EXISTS idx_suporte_chamados_status ON suporte_chamados(status,atualizado_em DESC)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_suporte_mensagens_chamado ON suporte_mensagens(chamado_id,id)')

def texto(v,nome,maximo):
    v=str(v or '').strip()
    if not v or len(v)>maximo: raise HTTPException(400,f'Informe {nome} (até {maximo} caracteres).')
    return v

def listar(get_db):
    with closing(get_db()) as c:
        chamados=[]
        for r in c.execute('''SELECT c.*,COUNT(m.id) total_mensagens
            FROM suporte_chamados c LEFT JOIN suporte_mensagens m ON m.chamado_id=c.id
            GROUP BY c.id ORDER BY CASE c.status WHEN 'aberto' THEN 0 WHEN 'em_analise' THEN 1 WHEN 'aguardando_resposta' THEN 2 ELSE 3 END,c.atualizado_em DESC'''):
            chamados.append(dict(r))
        totais={s:c.execute('SELECT COUNT(*) FROM suporte_chamados WHERE status=?',(s,)).fetchone()[0] for s in STATUS}
    return {'chamados':chamados,'totais':totais}

def detalhe(get_db,ident):
    with closing(get_db()) as c:
        chamado=c.execute('SELECT * FROM suporte_chamados WHERE id=?',(ident,)).fetchone()
        if not chamado: raise HTTPException(404,'Chamado não encontrado.')
        mensagens=[dict(r) for r in c.execute('SELECT * FROM suporte_mensagens WHERE chamado_id=? ORDER BY id',(ident,))]
    return {'chamado':dict(chamado),'mensagens':mensagens}

def abrir(get_db,body):
    assunto=texto(body.get('assunto'),'um assunto',100);descricao=texto(body.get('descricao'),'a descrição do problema',4000)
    referencia=str(body.get('referencia') or '').strip()[:300];t=agora()
    with closing(get_db()) as c,c:
        ident=c.execute('INSERT INTO suporte_chamados(assunto,descricao,referencia,status,criado_em,atualizado_em) VALUES(?,?,?,\'aberto\',?,?)',(assunto,descricao,referencia,t,t)).lastrowid
        c.execute('INSERT INTO suporte_mensagens(chamado_id,autor,texto,criado_em) VALUES(?,?,?,?)',(ident,'Solicitante',descricao,t))
    return detalhe(get_db,ident)

def responder(get_db,ident,body):
    mensagem=texto(body.get('texto'),'a resposta',4000);autor=str(body.get('autor') or 'Equipe do painel').strip()[:80] or 'Equipe do painel';t=agora()
    with closing(get_db()) as c,c:
        if not c.execute('SELECT 1 FROM suporte_chamados WHERE id=?',(ident,)).fetchone():raise HTTPException(404,'Chamado não encontrado.')
        c.execute('INSERT INTO suporte_mensagens(chamado_id,autor,texto,criado_em) VALUES(?,?,?,?)',(ident,autor,mensagem,t))
        c.execute("UPDATE suporte_chamados SET status='aguardando_resposta',atualizado_em=? WHERE id=?",(t,ident))
    return detalhe(get_db,ident)

def alterar_status(get_db,ident,body):
    status=str(body.get('status') or '')
    if status not in STATUS:raise HTTPException(400,'Status inválido.')
    with closing(get_db()) as c,c:
        if not c.execute('SELECT 1 FROM suporte_chamados WHERE id=?',(ident,)).fetchone():raise HTTPException(404,'Chamado não encontrado.')
        c.execute('UPDATE suporte_chamados SET status=?,atualizado_em=? WHERE id=?',(status,agora(),ident))
    return detalhe(get_db,ident)
