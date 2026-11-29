#!/usr/bin/env python3
"""Coleta lotes da Caixa por cidade usando os endpoints internos do portal.

    python3 coletar_portal.py SC 8761:PALHOCA lista.csv
    python3 coletar_portal.py SC 8873:SAO_JOSE 8621:FLORIANOPOLIS anel2.csv

O codigo da cidade sai de carregaListaCidades.asp (POST cmb_estado=UF).

O download estatico (/listaweb/Lista_imoveis_UF.csv) e barrado pelo bot manager
do portal neste ambiente; os endpoints POST que o proprio formulario usa passam.
Gera CSV no formato que scripts/triagem.py consome.
"""
import csv, html, os, re, subprocess, sys, tempfile, time, unicodedata

BASE = "https://venda-imoveis.caixa.gov.br/sistema"
RAIZ = "https://venda-imoveis.caixa.gov.br"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
# O portal exige cookie de sessao: sem ele os endpoints devolvem 302 para o
# validador antirrobo. Um arquivo por execucao basta.
CJ = os.path.join(tempfile.gettempdir(), "caixa-cookies-%d.txt" % os.getpid())


# Pagina de erro da borda (Azion) que serve o portal. Ela chega com status 504
# e ~10 KB de HTML -- passaria no teste de tamanho abaixo e seria lida como se
# fosse a ficha do lote, gerando campos vazios em vez de falha declarada.
ERRO_BORDA = ("Azion - Default error page", "error-header__title")

# Pausa entre paginas de detalhe. Era 0,4s ate 29/11/2026, quando o portal
# passou a responder 403 na busca por duas rodadas seguidas. A rotina pede
# cerca de 53 requisicoes por rodada e 106 por dia; em sete dias foram umas
# 740, sem contar as medicoes extras da semana. Nao se sabe o limite do portal,
# e nao se descobre de fora. Diante de 403, a conduta correta de um cliente bem
# comportado e' pedir menos e mais devagar -- nao insistir no mesmo ritmo.
# 2,0s triplica a duracao da coleta (de ~20s para ~1min por cidade), que e'
# custo irrelevante para quem roda duas vezes ao dia.
PAUSA_ENTRE_LOTES = 2.0


def pagina_de_erro(txt):
    return any(m in txt for m in ERRO_BORDA)


# Motivo da ultima falha de curl(), para que quem chama possa dizer o que houve
# em vez de supor. Ate 28/11/2026 a mensagem de busca vazia dizia que praca
# vazia e antirrobo "daqui se parecem". Deixaram de se parecer no dia em que o
# coletor passou a reconhecer a pagina de erro da borda: resposta recusada por
# pagina de erro e' bloqueio; resposta valida sem lote nenhum e' praca vazia.
ULTIMA_FALHA = {"motivo": ""}


def curl(url, data=None, tentativas=4):
    ULTIMA_FALHA["motivo"] = ""
    for n in range(tentativas):
        # 120s: em 23/11/2026 a propria borda do portal so desiste aos 120s, e
        # uma pagina simples levou 42s. O limite de 60s rejeitava como falha o
        # que era apenas lentidao do servidor.
        cmd = ["curl", "-sS", "--max-time", "120", "-b", CJ, "-c", CJ,
               "-H", "User-Agent: " + UA,
               "-H", "Referer: %s/busca-imovel.asp" % BASE]
        if data is not None:
            cmd += ["-X", "POST", "--data", data,
                    "-H", "Content-Type: application/x-www-form-urlencoded; charset=UTF-8",
                    "-H", "X-Requested-With: XMLHttpRequest"]
        cmd.append(url)
        r = subprocess.run(cmd, capture_output=True)
        try:
            txt = r.stdout.decode("utf-8")
        except UnicodeDecodeError:
            txt = r.stdout.decode("latin-1", "replace")
        if "302 Found" not in txt and len(txt) > 50 and not pagina_de_erro(txt):
            return txt
        if pagina_de_erro(txt):
            ULTIMA_FALHA["motivo"] = "pagina de erro da borda (bloqueio ou indisponibilidade)"
        elif "302 Found" in txt:
            ULTIMA_FALHA["motivo"] = "redirecionamento para o validador antirrobo"
        elif not txt:
            ULTIMA_FALHA["motivo"] = "resposta vazia ou tempo esgotado"
        else:
            ULTIMA_FALHA["motivo"] = "resposta curta demais para ser conteudo"
        time.sleep(2 * (n + 1))          # bot manager: recua e tenta de novo
    return ""


def sem_acento(t):
    return unicodedata.normalize("NFKD", t or "").encode(
        "ascii", "ignore").decode().lower()


def limpar(t):
    t = re.sub(r"<[^>]+>", " ", t or "")
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def campo(src, rotulo):
    m = re.search(rotulo + r"\s*:?\s*=?\s*<strong>(.*?)</strong>", src, re.S | re.I)
    return limpar(m.group(1)) if m else ""


def num(t):
    try:
        return float(str(t).replace(".", "").replace(",", "."))
    except ValueError:
        return 0.0


def modalidade(d, rx):
    """Le a modalidade do lote.

    Leilao SFI e Licitacao Aberta trazem um bloco de titulo com o nome do
    certame. Venda Online e Venda Direta nao trazem bloco nenhum -- a pagina
    so se distingue pelos endpoints que usa. Sem isto a modalidade sai vazia
    e o triagem.py pontua o lote com a nota neutra, justamente nas duas
    modalidades que o mandato prefere.
    """
    titulo = rx(r"font-size: 14pt;'><b>(.*?)</b>")
    if titulo:
        return titulo
    if "/venda-online/" in d or "Fazer uma proposta" in d:
        return "Venda Online"
    if "venda-direta" in d or "Compra Direta" in d:
        return "Venda Direta"
    return ""


def extrai(d, cod, uf, nome_cidade):
    def rx(p, g=1):
        m = re.search(p, d, re.S)
        return limpar(m.group(g)) if m else ""

    aval = rx(r"Valor de avalia\w+o:\s*R\$\s*([\d.,]+)")
    p_unico = rx(r"Valor m\w+nimo de venda:\s*(?:</?b>\s*)?R\$\s*([\d.,]+)")
    p1 = rx(r"Valor m\w+nimo de venda 1\w+ Leil\w+o:\s*R\$\s*([\d.,]+)")
    p2 = rx(r"Valor m\w+nimo de venda 2\w+ Leil\w+o:\s*R\$\s*([\d.,]+)")
    preco = p_unico or p2 or p1                  # piso efetivo de entrada
    desc = rx(r"desconto de ([\d.,]+)%")
    if not desc and num(aval) and num(preco):
        desc = ("%.2f" % ((1 - num(preco) / num(aval)) * 100)).replace(".", ",")

    end = rx(r"<strong>Endere\w+o:</strong><br>(.*?)</p>")
    mb = re.search(r",\s*([^,]+?)\s*-\s*CEP:", end)
    bairro = mb.group(1).strip() if mb else ""
    mpdf = re.search(r"ExibeDoc\('([^']*matricula[^']*)'\)", d)
    medt = re.search(r"ExibeDoc\('(/editais/(?!matricula)[^']*?\.PDF)'\)", d, re.I)
    mplat = re.search(r'SiteLeiloeiro\("([^"]+)"\)', d)
    datas = re.findall(r"Data d[aoe][^<]*?-\s*(\d{2}/\d{2}/\d{4})[^<]*", d)
    # O portal traz a situacao de ocupacao dentro de um comentario HTML: nao
    # aparece na tela, mas esta na fonte e e' informacao declarada pela Caixa.
    # Ate 09/10/2026 a pagina publicava "Situacao: Ocupado/Desocupado". Em
    # 10/10 o campo desapareceu de todos os lotes -- verificado em tres paginas
    # e confirmado pela ausencia da palavra "Situa" no HTML inteiro. Nao e'
    # falha de coleta: a fonte deixou de declarar a ocupacao. Quando nao vier,
    # grava-se NAO DECLARADO, nunca vazio: campo vazio se confunde com
    # desocupado, e supor desocupacao e' supor a seu favor.
    situacao = rx(r"Situa\w+o:\s*<strong>(.*?)</strong>") or "NAO DECLARADO"

    return {
        "Numero do imovel": campo(d, r"N\w+mero do im\w+vel") or cod,
        "UF": uf, "Cidade": nome_cidade, "Bairro": bairro, "Endereco": end,
        "Preco": preco, "Valor de avaliacao": aval, "Desconto": desc,
        "Preco 1o leilao": p1, "Preco 2o leilao": p2,
        "Tipo": campo(d, r"Tipo de im\w+vel"),
        "Quartos": campo(d, r"Quartos"),
        "Garagem": campo(d, r"Garagem"),
        "Area total": campo(d, r"\w+rea total"),
        "Area privativa": campo(d, r"\w+rea privativa"),
        # Terreno nao tem area privativa nem area total: a pagina traz
        # "Area do terreno = <strong>6.525,84m2</strong>". Sem este campo o
        # lote de terreno saia sem area alguma e reprovava o completa(),
        # derrubando a coleta da cidade inteira -- foi o que aconteceu em
        # 29/10/2026 com o lote 000001015918-6, em Sao Jose.
        "Area do terreno": campo(d, r"\w+rea do terreno"),
        "Matricula": campo(d, r"Matr\w+cula\(s\)"),
        # Apareceram em 10/10/2026, na mesma reformulacao que retirou a
        # situacao de ocupacao. "Averbacao dos leiloes negativos" diz se os
        # leiloes negativos anteriores foram averbados na matricula -- dado de
        # interesse direto para a due diligence.
        "Averbacao leiloes negativos": campo(d, r"Averba\w+o dos leil\w+es negativos"),
        "Inscricao imobiliaria": campo(d, r"Inscri\w+o imobili\w+ria"),
        "Comarca": campo(d, r"Comarca"),
        "Oficio": campo(d, r"Of\w+cio"),
        "Situacao": situacao,
        # A situacao entra tambem na descricao porque e' dali que o triagem.py
        # le a ocupacao. Sem isso todo lote sai como DESCONHECIDO.
        # A situacao entra tambem na descricao porque e' dali que o triagem.py
        # le a ocupacao. Com o campo nao declarado, nao se acrescenta nada --
        # a triagem deve cair no seu padrao e a rodada deve dizer isso.
        "Descricao": (rx(r"<strong>Descri\w+o:</strong><br>(.*?)</p>")
                      + ("" if situacao == "NAO DECLARADO"
                         else " " + situacao)).strip(),
        "Modalidade": modalidade(d, rx),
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


class ColetaIncompleta(RuntimeError):
    """O portal listou o lote e nao entregou o detalhe. Nunca confundir com
    lote que saiu da lista."""


ESSENCIAIS = ("Bairro", "Preco", "Valor de avaliacao")
# A area e' essencial, mas o campo que a carrega depende do tipo do imovel.
# Exigir "Area privativa" de todo lote foi um erro de aderencia do teste ao
# objeto: terreno nao tem area privativa por natureza, e em 29/10/2026 um
# terreno listado em Sao Jose fez a coleta da cidade inteira falhar oito vezes
# seguidas. A pagina estava completa; o teste e' que pedia o campo errado.
AREA_POR_TIPO = {"terreno": ("Area do terreno", "Area total"),
                 "_": ("Area privativa", "Area total", "Area do terreno")}


def campos_de_area(tipo):
    t = sem_acento(tipo or "")
    for chave, campos in AREA_POR_TIPO.items():
        if chave != "_" and chave in t:
            return campos
    return AREA_POR_TIPO["_"]


def completa(linha):
    """A pagina de detalhe as vezes responde 200 com o corpo vazio. O curl()
    aceita (nao e' 302 e tem corpo), o extrai() devolve a linha toda em branco
    e o lote entra na planilha sem bairro e sem preco -- que a triagem descarta
    como fora_do_bairro e o diff le como alteracao. Linha incompleta nao e'
    dado: ou se recoleta, ou a rodada falha em voz alta.

    A area entra por qualquer um dos campos que o tipo do imovel admite: basta
    UM preenchido. Apartamento declara area privativa; terreno, area do
    terreno. Ausencia de TODOS continua reprovando, que e' o caso real de
    pagina vazia."""
    if not all(linha.get(c) for c in ESSENCIAIS):
        return False
    return any(linha.get(c) for c in campos_de_area(linha.get("Tipo")))


def coletar_detalhe(cod, uf, nome_cidade, tentativas=4):
    for n in range(tentativas):
        d = curl(BASE + "/detalhe-imovel.asp", "hdnImovel=%s&hdnOrigem=index" % cod)
        if d:
            linha = extrai(d, cod, uf, nome_cidade)
            if completa(linha):
                return linha
        time.sleep(1.5 * (n + 1))
    return None


def buscar_ids(uf, cod_cidade, tentativas=4):
    """Devolve os codigos dos lotes que a busca lista para a cidade.

    A busca responde 200 com zero lotes de forma intermitente: em 04/10/2026
    Florianopolis veio vazia tres vezes e completa na quarta, com dois lotes
    inalterados. Zero lote e' praca vazia ou antirrobo, e daqui as duas se
    parecem -- por isso se repete a consulta antes de concluir que esta vazia,
    com a sessao reaquecida a cada volta."""
    for n in range(tentativas):
        curl(BASE + "/busca-imovel.asp")                   # aquece a sessao
        pesq = curl(BASE + "/carregaPesquisaImoveis.asp",
                    "hdn_estado=%s&hdn_cidade=%s&hdn_bairro=&hdn_tp_imovel=Selecione"
                    "&hdn_area_util=&hdn_faixa_vlr=&hdn_quartos=&hdn_vg_garagem="
                    "&hdn_modalidade=&strValorSimulador=&strAceitaFGTS="
                    "&strAceitaFinanciamento=" % (uf, cod_cidade))
        ids = []
        for v in re.findall(r"hdnImov\d+'\s+value=([\d_]+)", pesq):
            ids += [x for x in v.split("_") if x.strip()]
        if ids:
            return sorted(set(ids)), n + 1, ""
        # Sem lote: o motivo esta em ULTIMA_FALHA se a resposta foi recusada.
        # Se a resposta veio boa e nao tinha lote, a praca esta vazia de fato.
        motivo = ULTIMA_FALHA["motivo"] or ("resposta valida sem lote algum" if pesq
                                            else "resposta vazia")
        time.sleep(2.0 * (n + 1))
    return [], tentativas, motivo


def coletar(uf, cod_cidade, nome_cidade):
    ids, voltas, motivo = buscar_ids(uf, cod_cidade)
    if not ids:
        raise ColetaIncompleta(
            "%s/%s: a busca nao devolveu lote nenhum em %d tentativas. Motivo "
            "da ultima: %s. Nada foi gravado.%s" % (
                nome_cidade, uf, voltas, motivo,
                "" if "valida sem lote" not in motivo else
                " A resposta do portal veio boa e sem lote algum: isto e' praca"
                " vazia, nao bloqueio."))
    print("%s/%s: %d lotes no portal%s" % (
        nome_cidade, uf, len(ids),
        "" if voltas == 1 else " (busca vazia em %d tentativa(s) antes)" % (voltas - 1)),
        file=sys.stderr)

    linhas, falhos = [], []
    for i, cod in enumerate(ids, 1):
        linha = coletar_detalhe(cod, uf, nome_cidade)
        if linha is None:
            falhos.append(cod)
            print("  [%d/%d] %s FALHOU - detalhe incompleto em 4 tentativas"
                  % (i, len(ids), cod), file=sys.stderr)
            continue
        linhas.append(linha)
        print("  [%d/%d] %-14s %-22s %-12s %s" % (
            i, len(ids), cod, linha["Bairro"][:22], linha["Preco"],
            linha["Modalidade"][:20]), file=sys.stderr)
        time.sleep(PAUSA_ENTRE_LOTES)

    if falhos:
        raise ColetaIncompleta(
            "%s/%s: %d de %d lotes sem detalhe (%s). O portal listou o lote e "
            "nao entregou a pagina. Nada foi gravado: lista parcial faria o "
            "diff acusar saida que nao houve."
            % (nome_cidade, uf, len(falhos), len(ids), ", ".join(falhos)))
    return linhas


if __name__ == "__main__":
    uf, saida = sys.argv[1], sys.argv[-1]
    todas = []
    try:
        for par in sys.argv[2:-1]:
            cod, nome = par.split(":", 1)
            todas += coletar(uf, cod, nome)
    except ColetaIncompleta as e:
        print("FALHA NA COLETA DO PORTAL: %s" % e, file=sys.stderr)
        sys.exit(2)
    if todas:
        with open(saida, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(todas[0].keys()), delimiter=";")
            w.writeheader(); w.writerows(todas)
        print("gravado %s (%d lotes)" % (saida, len(todas)), file=sys.stderr)
