FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .
COPY gupshup.py .
COPY gupshup_vendeai.py .
COPY ranking_wabas.py .
COPY atribuicao_equipe.py .
COPY vendeai_mailing.py .
COPY fila_disparos.py .
COPY planilhas.py .
COPY transbordo.py .
COPY imagens_template.py .
COPY templates_lote.py .
COPY textos_templates.py .
COPY link_conversa.py .
COPY oferta_interna.py .
COPY campanhas_sms.py .
COPY lembretes_sms.py .
COPY vendeai_eventos.py .
COPY dossies.py .
COPY resultados.py .
COPY comissoes.py .
COPY custos_meta.py .
COPY qualidade_historico.py .
COPY webhook_saude.py .
COPY optout.py .
COPY conexoes_normais.py .
COPY oficiais_vendeai.py .
COPY contatos_externos.py .
COPY supervisor_milone.py .
COPY suporte.py .
COPY templates ./templates

EXPOSE 80

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:80/login', timeout=2)" || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "80", "--proxy-headers", "--forwarded-allow-ips=*"]
