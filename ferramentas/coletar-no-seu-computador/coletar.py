#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Coleta os lotes da Caixa em Palhoca, Sao Jose e Florianopolis.

PARA QUE ISTO EXISTE
--------------------
Desde 28/11/2026 a borda da Caixa (Azion) recusa, com HTTP 403, o endereco de
saida do ambiente onde a varredura automatica roda -- e recusa em todo o dominio
caixa.gov.br, inclusive na pagina inicial do banco, que a rotina nunca pediu.
Nao ha como destravar aquilo de dentro, e nao se contorna controle de quem
publica. De um computador domestico o endereco de saida e' outro, e muito
provavelmente nao esta barrado.

Este arquivo faz SO a coleta -- a parte que depende da sua rede. Ele grava um
CSV; a triagem, a precificacao e a planilha continuam sendo feitas no
acompanhamento, a partir desse CSV.

NAO PRECISA INSTALAR NADA alem do Python. Usa apenas a biblioteca padrao.

COMO USAR
---------
    python coletar.py

Grava, na mesma pasta, um arquivo chamado
    caixa-AAAA-MM-DD-HHh.csv
e escreve na tela o que encontrou. Mande esse arquivo no nosso acompanhamento.
"""
import csv
import datetime
import gzip
import html
import http.cookiejar
import io
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://venda-imoveis.caixa.gov.br/sistema"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
CIDADES = [("8761", "PALHOCA"), ("8873", "SAO_JOSE"), ("8621", "FLORIANOPOLIS")]
PAUSA = 2.0          # segundos entre paginas de detalhe: pedir devagar
ERRO_BORDA = ("Azion - Default error page", "error-header__title")

_cookies = http.cookiejar.CookieJar()
_abridor = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(_cookies))


def pagina_de_erro(txt):
    return any(m in txt for m in ERRO_BORDA)


def pedir(url, dados=None, tentativas=4):
    """GET ou POST, com cookie de sessao. Devolve texto, ou '' se falhar."""
    corpo = dados.encode("utf-8") if dados is not None else None
    cabecalhos = {"User-Agent": UA, "Referer": BASE + "/busca-imovel.asp",
                  "Accept-Encoding": "gzip"}
    if corpo is not None:
        cabecalhos["Content-Type"] = ("application/x-www-form-urlencoded;"
                                      " charset=UTF-8")
        cabecalhos["X-Requested-With"] = "XMLHttpRequest"
    for n in range(tentativas):
        try:
            req = urllib.request.Request(url, data=corpo, headers=cabecalhos)
            with _abridor.open(req, timeout=120) as r:
                bruto = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    bruto = gzip.decompress(bruto)
            txt = bruto.decode("utf-8", "replace")
            if len(txt) > 50 and not pagina_de_erro(txt):
                return txt
            if pagina_de_erro(txt):
                print("   (resposta recusada: pagina de erro da borda)",
                      file=sys.stderr)
        except urllib.error.HTTPError as e:
            print("   (HTTP %s)" % e.code, file=sys.stderr)
        except Exception as e:
            print("   (%s)" % e, file=sys.stderr)
        time.sleep(2 * (n + 1))
    return ""


def limpar(t):
    t = re.sub(r"<[^>]+>", " ", t or "")
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def campo(src, rotulo):
    m = re.search(rotulo + r"\s*:?\s*=?\s*<strong>(.*?)</strong>", src,
                  re.S | re.I)
    return limpar(m.group(1)) if m else ""


def sem_acento(t):
    return unicodedata.normalize("NFKD", t or "").encode(
        "ascii", "ignore").decode().lower()


AREA_POR_TIPO = {"terreno": ("Area do terreno", "Area total"),
                 "_": ("Area privativa", "Area total", "Area do terreno")}


def campos_de_area(tipo):
    t = sem_acento(tipo or "")
    for chave, campos in AREA_POR_TIPO.items():
        if chave != "_" and chave in t:
            return campos
    return AREA_POR_TIPO["_"]


def completa(linha):
    if not all(linha.get(c) for c in ("Bairro", "Preco", "Valor de avaliacao")):
        return False
    return any(linha.get(c) for c in campos_de_area(linha.get("Tipo")))


RAIZ = "https://venda-imoveis.caixa.gov.br"


def extrai(d, cod, cidade):
    """Extrai as 36 colunas, as MESMAS do coletor do acompanhamento.

    O esquema tem de bater coluna por coluna: o conferidor de coleta acusa
    campo que esvazia em bloco, e um CSV com menos colunas seria lido como
    "a fonte deixou de declarar estes dados" -- alarme falso, e dos piores,
    porque parece fato do mercado.
    """
    def rx(p, g=1):
        m = re.search(p, d, re.S)
        return limpar(m.group(g)) if m else ""

    aval = rx(r"Valor de avalia\w+o:\s*R\$\s*([\d.,]+)")
    p_unico = rx(r"Valor m\w+nimo de venda:\s*(?:</?b>\s*)?R\$\s*([\d.,]+)")
    p1 = rx(r"Valor m\w+nimo de venda 1\w+ Leil\w+o:\s*R\$\s*([\d.,]+)")
    p2 = rx(r"Valor m\w+nimo de venda 2\w+ Leil\w+o:\s*R\$\s*([\d.,]+)")
    preco = p_unico or p2 or p1            # piso efetivo de entrada
    desc = rx(r"desconto de ([\d.,]+)%")
    if not desc and aval and preco:
        def n(t):
            try:
                return float(t.replace(".", "").replace(",", "."))
            except ValueError:
                return 0.0
        if n(aval):
            desc = ("%.2f" % ((1 - n(preco) / n(aval)) * 100)).replace(".", ",")

    end = rx(r"<strong>Endere\w+o:</strong><br>(.*?)</p>")
    mb = re.search(r",\s*([^,]+?)\s*-\s*CEP:", end)
    mpdf = re.search(r"ExibeDoc\('([^']*matricula[^']*)'\)", d)
    medt = re.search(r"ExibeDoc\('(/editais/(?!matricula)[^']*?\.PDF)'\)", d, re.I)
    mplat = re.search(r'SiteLeiloeiro\("([^"]+)"\)', d)
    datas = re.findall(r"Data d[aoe][^<]*?-\s*(\d{2}/\d{2}/\d{4})[^<]*", d)
    situacao = rx(r"Situa\w+o:\s*<strong>(.*?)</strong>") or "NAO DECLARADO"

    titulo = rx(r"font-size: 14pt;'><b>(.*?)</b>")
    if titulo:
        modalidade = titulo
    elif "/venda-online/" in d or "Fazer uma proposta" in d:
        modalidade = "Venda Online"
    else:
        modalidade = "Venda Direta"

    return {
        "Numero do imovel": campo(d, r"N\w+mero do im\w+vel") or cod,
        "UF": "SC", "Cidade": cidade,
        "Bairro": mb.group(1).strip() if mb else "",
        "Endereco": end,
        "Preco": preco, "Valor de avaliacao": aval, "Desconto": desc,
        "Preco 1o leilao": p1, "Preco 2o leilao": p2,
        "Tipo": campo(d, r"Tipo de im\w+vel"),
        "Quartos": campo(d, r"Quartos"),
        "Garagem": campo(d, r"Garagem"),
        "Area total": campo(d, r"\w+rea total"),
        "Area privativa": campo(d, r"\w+rea privativa"),
        "Area do terreno": campo(d, r"\w+rea do terreno"),
        "Matricula": campo(d, r"Matr\w+cula\(s\)"),
        "Averbacao leiloes negativos": campo(d, r"Averba\w+o dos leil\w+es negativos"),
        "Inscricao imobiliaria": campo(d, r"Inscri\w+o imobili\w+ria"),
        "Comarca": campo(d, r"Comarca"),
        "Oficio": campo(d, r"Of\w+cio"),
        "Situacao": situacao,
        "Descricao": (rx(r"<strong>Descri\w+o:</strong><br>(.*?)</p>")
                      + ("" if situacao == "NAO DECLARADO"
                         else " " + situacao)).strip(),
        "Modalidade": modalidade,
        "Edital": rx(r"Edital:&nbsp;([^<]+)"),
        "Leiloeiro": rx(r"Leiloeiro\(a\):\s*([^<]+)"),
        "Plataforma": mplat.group(1) if mplat else "",
        "Data certame": " / ".join(datas),
        "Condominio (regra)": rx(r"Condom\w+nio:\s*([^<]+)"),
        "Tributos (regra)": rx(r"Tributos:\s*([^<]+)"),
        "Formas de pagamento": rx(r"FORMAS DE PAGAMENTO ACEITAS:(.*?)REGRAS PARA"),
        "Aceita FGTS": "SIM" if re.search(r"utiliza\w+o de FGTS", d) else "NAO",
        "Aceita financiamento": "SIM" if re.search(
            r"[Ff]inanciamento habitacional|Permite financiamento|parcelad", d) else "NAO",
        "Matricula PDF": (RAIZ + mpdf.group(1)) if mpdf else "",
        "Edital PDF": (RAIZ + medt.group(1)) if medt else "",
        "Link": "%s/detalhe-imovel.asp?hdnimovel=%s" % (BASE, cod),
    }


def buscar_ids(cod_cidade):
    for n in range(4):
        pedir(BASE + "/busca-imovel.asp")          # aquece a sessao
        pesq = pedir(BASE + "/carregaPesquisaImoveis.asp",
                     "hdn_estado=SC&hdn_cidade=%s&hdn_bairro=&hdn_tp_imovel=Selecione"
                     "&hdn_area_util=&hdn_faixa_vlr=&hdn_quartos=&hdn_vg_garagem="
                     "&hdn_modalidade=&strValorSimulador=&strAceitaFGTS="
                     "&strAceitaFinanciamento=" % cod_cidade)
        ids = []
        for v in re.findall(r"hdnImov\d+'\s+value=([\d_]+)", pesq):
            ids += [x for x in v.split("_") if x.strip()]
        if ids:
            return sorted(set(ids))
        time.sleep(2.0 * (n + 1))
    return []


def main():
    agora = datetime.datetime.now()
    saida = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "caixa-%s.csv" % agora.strftime("%Y-%m-%d-%Hh"))
    todas, falhou = [], []
    for cod, nome in CIDADES:
        print("\n%s: procurando..." % nome)
        ids = buscar_ids(cod)
        if not ids:
            print("%s: a busca nao devolveu lote nenhum." % nome)
            falhou.append(nome)
            continue
        print("%s: %d lotes na lista. Abrindo as fichas..." % (nome, len(ids)))
        for i, cod_lote in enumerate(ids, 1):
            d = pedir(BASE + "/detalhe-imovel.asp",
                      "hdnImovel=%s&hdnOrigem=index" % cod_lote)
            linha = extrai(d, cod_lote, nome) if d else {}
            if not completa(linha):
                print("  [%d/%d] %s SEM FICHA COMPLETA" % (i, len(ids), cod_lote))
                falhou.append(cod_lote)
                continue
            todas.append(linha)
            print("  [%d/%d] %-15s %-22s %s" % (
                i, len(ids), cod_lote, linha["Bairro"][:22], linha["Preco"]))
            time.sleep(PAUSA)

    if not todas:
        print("\nNADA FOI COLETADO. Nenhum arquivo gravado.")
        print("Se apareceu 'pagina de erro da borda' ou 'HTTP 403' acima, a")
        print("Caixa esta recusando tambem esta rede. Avise no acompanhamento.")
        return 2

    with open(saida, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(todas[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(todas)
    print("\n" + "=" * 62)
    print("PRONTO: %d lotes gravados em" % len(todas))
    print("   %s" % saida)
    if falhou:
        print("\nATENCAO: %d item(ns) sem ficha completa: %s" % (
            len(falhou), ", ".join(str(x) for x in falhou)))
        print("Mande o arquivo de todo modo e mencione esta mensagem.")
    print("\nAgora mande este arquivo .csv no nosso acompanhamento.")
    print("=" * 62)
    return 0


if __name__ == "__main__":
    sys.exit(main())
