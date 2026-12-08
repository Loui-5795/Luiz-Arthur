# Repasse — projeto de garimpo de imóveis em leilão

Documento de passagem de bastão. Escrito para que **outro agente de IA** assuma
este projeto sem repetir o que já foi descoberto, e para que não reintroduza os
defeitos que já foram corrigidos.

Data de corte: **08/12/2026**. Repositório: `Loui-5795/Luiz-Arthur`, branch
`claude/venda-imoveis-caixa-access-22lqqc`. **175 commits, 141 planilhas
geradas, 142 coletas, 102 dias de operação** desde 28/08/2026.

> **Estado em 08/12/2026, leia primeiro:** a coleta está **interrompida há onze
> dias**. A borda da Caixa (Azion) responde **HTTP 403** ao endereço de saída
> deste ambiente, **em todo o domínio `caixa.gov.br`** — ver §4.5. Vinte e uma
> rodadas não entregues estão registradas em `dados/rodadas-nao-entregues.csv`.
> O caminho preparado é `ferramentas/coletar-no-seu-computador/`, que a
> investidora roda na própria rede.

Quem usa: **contadora e perita**, investidora pessoa física, sem experiência em
programação. Pediu escrita em português culto formal. Não lê código — lê
planilha e texto.

---

## 1. O que o projeto faz

Varre o estoque de imóveis retomados da Caixa duas vezes por dia, tria contra um
mandato de investimento escrito, precifica os sobreviventes e entrega uma
planilha `.xlsx` na conversa com a usuária.

O projeto **não lista leilões** — isso qualquer site faz. Ele separa oportunidade
real de armadilha, e o número que decide não é o desconto anunciado: é o **Custo
Total de Aquisição (CTA)** contra o **Valor de Venda Rápida (VVR)**.

### Os dois princípios que governam tudo

1. **Desconto não é lucro.** Um lote com 40% de desconto sobre uma avaliação que
   ninguém auditou, ocupado, com condomínio atrasado sem teto, é prejuízo.
2. **O edital manda.** Regra geral serve para triagem. Decisão de lance se toma
   lendo o edital daquele lote e a matrícula daquele imóvel. Quando não se leu,
   diz-se que não se leu.

---

## 2. O mandato

Fonte única: `perfil-investidor.md` na raiz. **Todo corte, score e critério lê
de lá.** Mudou a estratégia? Muda o arquivo, não os scripts.

| | |
|---|---|
| Praça-alvo (núcleo) | Palhoça/SC — bairro **Bela Vista** |
| 1º anel (entra na varredura) | Pedra Branca, Passa Vinte, Aririú, Jardim Eldorado, Ponte do Imaruim, Caminho Novo |
| 2º anel (só acompanhar) | São José e Florianópolis continental |
| Capital à vista | R$ 50.000 a R$ 100.000 |
| Tese de saída | Revenda (flip), ciclo de 6 a 12 meses |
| Margem líquida mínima | **25% sobre o CTA** |
| Desconto anunciado mínimo | 25% |
| Fator de deságio do VVR | 0,88 (venda em 90 dias) |
| Custo de venda | 6% de corretagem |

**Três parâmetros seguem `A DEFINIR`** e a varredura roda com o padrão da skill,
registrando a pendência: aceita financiamento, aceita FGTS, tolerância a
ocupação e a risco jurídico.

---

## 3. Arquitetura

```
.claude/skills/leilao-imoveis/
├── SKILL.md                      # papel do agente, fluxo, critérios de corte
├── references/                   # marco legal, modalidades da Caixa,
│   │                             # due diligence, fontes, fórmulas e pesos
│   └── 01..05-*.md
├── scripts/
│   ├── coletar_portal.py   179 l # coleta o estoque da Caixa
│   ├── triagem.py          265 l # aplica os cortes do mandato
│   ├── viabilidade.py      359 l # CTA, margem, lance máximo
│   ├── comparaveis.py      160 l # levanta o mercado (VVR)
│   ├── historico.py         75 l # registra lotes que saem da lista
│   ├── planilha.py         344 l # monta o .xlsx com fórmulas
│   ├── conferir_planilha.py 72 l # valida as fórmulas do .xlsx
│   └── varredura.sh         83 l # ciclo completo, para cron no desktop
└── templates/                    # ficha de oportunidade, schema do pipeline
```

Dados e saídas, na raiz do repositório: `perfil-investidor.md` (mandato),
`pipeline.csv` (estado corrente da triagem), `dados/` (coletas datadas,
comparáveis, histórico de saídas), `planilhas/` (entregas), `relatorios/`,
`docs/` (rede, desktop, rotina).

### Fluxo de uma rodada

```
coletar_portal.py  →  dados/caixa-lotes-AAAA-MM-DD-HHh.csv
        ↓
historico.py  (diff contra a coleta anterior)  →  dados/historico-saidas.csv
        ↓
triagem.py  (cortes do mandato)  →  pipeline.csv
        ↓
comparaveis.py  (só se o levantamento tiver 7 dias ou mais)
        ↓
planilha.py  →  planilhas/varredura-AAAA-MM-DD-HHh.xlsx
        ↓
conferir_planilha.py  (nenhuma planilha se entrega com célula em erro)
        ↓
SendUserFile + resumo de até 3 linhas + commit e push
```

Passo a passo operacional com os comandos exatos: `docs/rotina-varredura.md`.

---

## 4. Restrições do ambiente — leia antes de mexer

Estas quatro coisas custaram horas de descoberta. Ignorá-las faz o novo agente
repetir o caminho.

### 4.1 O CSV estático da Caixa está barrado

`https://venda-imoveis.caixa.gov.br/listaweb/Lista_imoveis_UF.csv` é a via
óbvia e **não funciona**: o portal roda um antirrobô (Radware/ShieldSquare) que
redireciona para `validate.perfdrive.com`. Testado 5 vezes, 5 redirecionamentos.

**A via que funciona** são os endpoints POST que o próprio formulário de busca
usa — é o que o `coletar_portal.py` faz:

| Endpoint | Método | Para quê |
|---|---|---|
| `/sistema/busca-imovel.asp` | GET | aquece a sessão, pega o cookie ASPSESSIONID |
| `/sistema/carregaListaCidades.asp` | POST `cmb_estado=UF` | códigos das cidades |
| `/sistema/carregaPesquisaImoveis.asp` | POST `hdn_estado`, `hdn_cidade` | códigos dos lotes |
| `/sistema/detalhe-imovel.asp` | **POST** `hdnImovel`, `hdnOrigem` | a ficha completa |

Dois detalhes que quebram silenciosamente:

- **Cookie de sessão é obrigatório.** Sem ele, 302 para o validador.
- **A ficha só vem por POST.** O mesmo `detalhe-imovel.asp` por GET é barrado.

Ganho colateral: a ficha por POST é **mais rica** que o CSV — traz matrícula,
comarca, ofício, inscrição imobiliária, formas de pagamento aceitas e as regras
de condomínio e tributos.

Códigos de cidade em uso: `8761` Palhoça, `8873` São José, `8621` Florianópolis.

### 4.2 A política de rede do ambiente bloqueia por domínio

Sessões na nuvem alcançam só os domínios liberados. Hoje funcionam
`caixa.gov.br` e `imoveis-sc.com.br`. **Não** funcionam: `zapimoveis.com.br` e
`vivareal.com.br` (403 de Cloudflare mesmo com User-Agent de navegador),
`chavesnamao`, `mgfimoveis`, `buskaza` (bloqueio no gateway), `viacep.com.br`
e `api.telegram.org`.

Como editar a lista: `docs/liberar-rede.md`. **A alteração só vale em sessão
nova** — a sessão aberta mantém a política com que nasceu.

### 4.3 O LibreOffice não carrega nem um arquivo trivial

O recálculo canônico de `.xlsx` seria `soffice --convert-to`. Neste contêiner
ele falha com `Error: source file could not be loaded` até num arquivo de duas
células — testado para isolar, o defeito é do ambiente, não do arquivo.

Substituto: `conferir_planilha.py` lê as fórmulas **como estão gravadas dentro
do .xlsx**, resolve as referências entre células e avalia cada uma. Confere
contra a saída do `viabilidade.py`. Não substitui abrir no Excel, e isso deve
ser dito à usuária sempre que a verificação for relatada.

### 4.4 O contêiner é efêmero e a fila de disparos falha

O que não for commitado desaparece. `openpyxl` costuma precisar de reinstalação
(`pip install openpyxl`) a cada contêiner novo.

Em 20/09 **três disparos da rotina acumularam na fila** e chegaram juntos. O
portal só expõe o estado corrente, então não há como reconstituir as janelas
perdidas: atendeu-se com uma varredura só, e isso foi relatado à usuária como
falha de entrega, não escondido. Se voltar a ocorrer, a alternativa é a rotina
abrir sessão nova a cada disparo em vez de acordar a sessão persistente — mais
confiável, ao custo de a planilha chegar por notificação.

### 4.5 O bloqueio de 28/11/2026 — o estado atual, e como diagnosticá-lo

Desde a noite de **28/11/2026** a borda da Caixa responde **HTTP 403** com a
página de erro padrão da Azion. **Não é o endpoint de busca, não é o portal de
leilões e não é o volume de requisições da rotina.** A medição que decidiu:
`www.caixa.gov.br` — a página inicial do banco, host que esta rotina **nunca
requisitou** — devolve o mesmo 403. **A recusa é do endereço de saída do
ambiente, em todo o domínio.**

Evidência adicional: o contêiner da sessão foi reconstruído entre rodadas, o que
normalmente troca o endereço de saída, e **o bloqueio permaneceu idêntico** —
indício de recusa de **faixa** do provedor, não de endereço individual. Faixa de
datacenter tende a ser permanente, porque é regra de política e não medida de
contenção.

**Regra de diagnóstico que fica, e que custou três dias de hipótese errada:**
diante de bloqueio, **a primeira medição é num host vizinho que a rotina não
usa**. Custa uma requisição e separa de uma vez *"bloquearam o que eu faço"* de
*"bloquearam quem eu sou"*. Só depois valem hipóteses sobre ritmo, cabeçalhos ou
endpoint. Eu fiz ao contrário: alterei a pausa entre requisições sob a hipótese
do volume — providência correta como conduta, inútil como teste, porque o 403
ocorre na busca, **antes** de qualquer página de detalhe.

**Nunca contornar.** Não se troca identificação, não se varia origem, não se
procura rota alternativa — seja o dado público ou não. Reporta-se o bloqueio e
oferecem-se as alternativas legítimas.

Os quatro modos de falha do portal já observados, com o que cada um significa:

| Código | Página | Diagnóstico | Conduta |
|---|---|---|---|
| **504** | erro da borda | origem da Caixa não responde | passa sozinho, esperar |
| **403** | erro da borda | recusa ao endereço de saída | política de quem publica |
| **302** | redireciona | sessão não aquecida ou validador antirrobô | reaquecer e repetir |
| **200** | resposta válida, zero lote | **praça vazia de fato** | registrar estoque zero |

### 4.6 O coletor avulso, para rodar na rede da investidora

`ferramentas/coletar-no-seu-computador/` — `coletar.py` (232 linhas, **só
biblioteca padrão**: sem `openpyxl`, sem `curl`, sem instalação de pacote),
`coletar.bat` para duplo clique no Windows, `COMO-USAR.md` em linguagem
corrente.

**A divisão é deliberada:** o computador dela faz **só a coleta**, que é a parte
que depende da rede; triagem, precificação e planilha continuam no
acompanhamento, a partir do CSV.

**Cuidado que custou mais trabalho que o próprio coletor:** o esquema tem de
bater **coluna por coluna** com o do `coletar_portal.py` — 36 colunas, mesmos
nomes, mesma ordem. Um CSV mais curto seria lido pelo `conferir_coleta.py` como
*campo que esvaziou em bloco*, que é o alarme de mudança na fonte — e dos piores
alarmes falsos possíveis, porque **parece fato do mercado**. Verificado por
comparação com o cabeçalho de um CSV real.

Testado offline em oito casos (página de erro recusada, 36 campos extraídos,
desconto calculado quando não declarado, terreno aceito pela área do terreno,
lote sem preço recusado, coleta vazia sem gravar nada, coleta boa gerando CSV
legível, esquema idêntico). **Não pôde ser testado contra o portal real** — a
rede daqui está barrada. Limitação declarada, não suposição favorável.

---

## 5. Defeitos já encontrados e corrigidos

**Não reintroduza.** Todos eram silenciosos: produziam número errado sem erro.

| Defeito | Efeito | Correção |
|---|---|---|
| `"45,61m2"` lido como **45,612** — o dígito da unidade sobrevivia ao filtro de caracteres | contaminava toda área privativa, e por consequência VVR e custo de reforma | cortar a unidade (`m2`/`m²`) antes de limpar o número |
| Página lida como latin-1 quando é UTF-8 | o soft hyphen do mojibake não é `\w`, então todo rótulo com acento (`mínimo`, `condomínio`) falhava no regex | decodificar UTF-8, com latin-1 só de reserva |
| Situação de ocupação não chegava ao `triagem.py`, que a lê do campo de descrição | todo lote saía `DESCONHECIDO` e o peso de posse no score ficava errado | anexar a situação à descrição na coleta |
| Modalidade vazia em Venda Online e Venda Direta | essas páginas não têm bloco de título de certame; o `triagem.py` dava nota neutra de segurança jurídica (5/10 em vez de 9) justamente nas duas modalidades que o mandato prefere | detectar pelos endpoints (`/venda-online/`, "Fazer uma proposta") |

**Peculiaridade da fonte:** a situação de ocupação vinha dentro de um
**comentário HTML** — não aparecia na tela do portal, mas estava no
código-fonte. **Em 10/10/2026 a Caixa retirou o campo de todos os lotes**;
desde então grava-se `NAO DECLARADO`, nunca vazio, porque campo vazio se
confunde com desocupado e supor desocupação é supor a favor.

### 5.1 Defeitos corrigidos entre 29/09 e 08/12 — a segunda safra

| Defeito | Efeito | Correção |
|---|---|---|
| `IF()` dentro da fórmula de VVR na planilha | o `conferir_planilha.py` não avalia `IF()` e acusava 15 erros | escolher a banda de área **em Python, na montagem**, não por fórmula na célula |
| `ESSENCIAIS` exigia `Area privativa` de **todo** lote | **terreno não tem área privativa por natureza**: o lote reprovava o teste de completude e derrubava a coleta da cidade inteira | campos de área **por tipo de imóvel** (`AREA_POR_TIPO`) |
| Dedup do histórico de saídas pela chave `id` | lote que sai **duas vezes** teria a segunda saída apagada em silêncio | chave `(data_saida, id)` |
| `panorama.py` contava cada lote pela **primeira** versão | lote que muda de modalidade seguia somando na coluna antiga, numa tabela que existe para dizer o que vale **hoje** | contar pela versão mais recente |
| `curl()` aceitava qualquer resposta com mais de 50 caracteres | **a página de erro da borda tem 10.427 bytes** e seria lida como ficha de imóvel, gerando lote de campos vazios em vez de falha declarada | reconhecer a página de erro (`pagina_de_erro`) e recusá-la |
| Tempo-limite de 60 s no `curl()` | a própria borda do portal só desiste aos 120 s, e uma página simples levou 42 s — lentidão era classificada como falha | 120 s |
| Mensagem de falha dizia que praça vazia e antirrobô "daqui se parecem" | **deixou de ser verdade** quando o coletor aprendeu a reconhecer a página de erro: ele sabia a diferença e não a dizia | `ULTIMA_FALHA` registra o motivo e a mensagem o reproduz |
| CSV de controle escrito à mão, com `;` dentro de um campo | três de nove linhas com campos a mais, **num arquivo que continuava bem formado aos olhos** — o leitor de CSV não reclama, só põe os dados nas colunas erradas | `csv.writer` sempre, e conferir a contagem de campos de cada linha |

**Três lições de método que valem mais que os consertos**, porque se repetiram:

1. **Teste de validade verifica identidade, não tamanho.** "Veio alguma coisa?"
   não responde "veio a coisa certa?".
2. **Arquivo bem formado não é arquivo correto.** Foi o vício do `;` no CSV e o
   da concatenação com `tail -n +2` entre esquemas diferentes (29/10). Dado
   delimitado só se grava com ferramenta que conheça o delimitador.
3. **Instrumento que ganha capacidade nova e conserva a mensagem antiga mente
   por omissão** — diz que não sabe o que já sabe. Ao melhorar o instrumento,
   revise o que ele **declara**, não só o que ele faz.

---

## 6. O que já se sabe da praça-alvo

### 6.1 Referência de mercado — Bela Vista, Palhoça (23/09/2026)

Levantada de anúncios ativos em `imoveis-sc.com.br`. Anúncio é preço pedido,
não preço fechado — daí o deságio de 0,88.

| Métrica | Valor | Base |
|---|---|---|
| Mediana apto 2 dorm. | R$ 275.000 | n=26 |
| Mediana casa | R$ 479.000 | n=53 |
| Apto 3 dorm. | **nenhum anúncio no bairro** | n=0 |
| **R$/m² da banda 42–49 m²** | **R$ 5.913** | n=13 — é esta que entra no VVR |
| Condomínio mediano | R$ 399/mês | n=20 |

**Fórmula do VVR:** `área privativa × R$ 5.913 × 0,88`.

Por que a banda e não a mediana crua: a mediana de R$ 275.000 corresponde a área
mediana de 49 m², e o estoque da Caixa no bairro tem 43,80 a 45,61 m². Usar a
mediana crua superestima o VVR.

Série histórica do R$/m²: 16/09 → R$ 5.920 (n=14); 23/09 → R$ 5.913 (n=13),
−0,1%. Uma semana não é tendência; a série existe para que uma queda de VVR não
seja confundida com movimento no portal.

**Leitura:** Bela Vista é mercado de 2 dormitórios. 3 dormitórios não tem
liquidez comprovada ali e não serve à tese de flip.

### 6.2 Os três lotes da praça-alvo, e por que nenhum fecha

> **Retrato de 28/09/2026, mantido pelo valor histórico.** Em 28/11 o estoque
> era de 47 lotes, com 11 aprovados e 9 em Bela Vista. A conclusão desta seção
> — *o negócio existe, o capital não alcança* — **foi superada pela de §6.8**:
> o obstáculo decisivo não é só o caixa, é a distância de 19,4 pontos entre o
> desconto que o mandato exige e o que esta praça oferece.

Todos apartamento de 2 dormitórios com 1 vaga, **todos ocupados**, **todos
Leilão SFI**, todos com matrícula individualizada. Preço = piso do 2º leilão.

| Imóvel | Área priv. | Avaliação | Lance | VVR | CTA | Margem |
|---|---|---|---|---|---|---|
| 878770360836-7 | 45,61 m² | R$ 240.000 | R$ 144.000 | R$ 237.329 | R$ 219.842 | **+1,48%** |
| 878770561220-5 | 43,80 m² | R$ 252.000 | R$ 151.200 | R$ 227.911 | R$ 226.708 | **−5,50%** |
| 878771588251-5 | 43,80 m² | R$ 258.000 | R$ 168.933 | R$ 227.911 | R$ 246.073 | **−12,94%** |

Mínimo exigido: 25%. **O obstáculo decisivo não é a margem, é o caixa:** nenhum
dos 7 lotes de Palhoça aceita financiamento, e no melhor cenário o desembolso do
melhor lote é R$ 183 mil contra R$ 100 mil de capital — faltam R$ 83 mil.

Sensibilidade do melhor lote: otimista 21,9%; otimista com venda a preço de
anúncio 38,5%; base 1,48%; pessimista −18,7%. **O negócio existe; o capital não
alcança.**

### 6.3 A avaliação da Caixa não resiste a conferência

Dois lotes no **mesmo endereço** (Av. Paulo Roberto Vidal, 2050), mesma metragem
(50,87 m² totais / 43,80 m² privativos), mesmo CEP e inscrição imobiliária
diferindo só no dígito do bloco foram avaliados em **R$ 258.000 e R$ 223.000** —
15,7% de diferença. E a Caixa rotulou um como *Bela Vista* e o outro como
*Lot. Pq. Vale Verde*. Consequência prática: o rótulo de bairro do portal **não
é filtro confiável** de praça-alvo.

### 6.4 O que a modalidade determina (n=18)

> **Contagem de 28/09/2026.** Em 08/12 são **67 lotes distintos em 142
> coletas**: 53 em Leilão SFI, 8 em Licitação Aberta, 5 em Venda Online.
> Recalcule sempre com o `panorama.py` — a tabela à mão envelhece sem parecer
> velha. **As duas leituras desta seção continuam válidas:** o teto de
> condomínio acompanha a modalidade, o financiamento não.

| Modalidade | Lotes | Teto de condomínio | Permite financiamento |
|---|---|---|---|
| Leilão SFI | 15 | **0** | 0 |
| Licitação Aberta | 1 | 1 | 0 |
| Venda Online | 2 | 2 | 1 |

O **teto de condomínio acompanha a modalidade**: nenhum SFI tem; todos os lotes
fora do SFI limitam a 10% da avaliação, com a Caixa pagando o excedente. Num
lote de R$ 240 mil o teto é R$ 24 mil, acima da premissa de R$ 12 mil — **não
melhora o cenário base, elimina a cauda**.

O **financiamento não acompanha a modalidade**: dos dois lotes de Venda Online,
um permite SBPE e o outro é "exclusivamente à vista". Confere-se lote a lote.

### 6.5 Como os lotes saem da lista (n=5, todas no 2º anel)

> **SUPERADA por §6.10, que mede o mesmo em n=25.** Mantida porque registra o
> estado do conhecimento em 28/09 e porque a ressalva final dela — *um único
> lote que saia entre as duas datas derruba a conclusão* — **foi honrada**: em
> 15 de 15 lotes que chegaram ao 1º leilão, nenhum saiu antes do 2º. Note que
> a redação antiga dizia `5 de 5` **sem explicitar o denominador**, vício
> corrigido em 28/11.

| Constatação | n | Conclusão |
|---|---|---|
| Saiu só após esgotar **as duas** datas de certame | 5 de 5 | nenhum saiu entre o 1º e o 2º leilão |
| Piso na saída, sobre a avaliação | mediana 60,0% | é o piso do 2º leilão |
| Atraso do portal entre certame e baixa | 1 dia, 2 vezes | lote na lista no dia seguinte não é deserto |

Se algum tivesse sido arrematado no 1º leilão, teria saído antes da segunda
data. Nenhum saiu: **nesta praça o 1º leilão não fecha**, e o preço que
interessa é o do 2º. Isso sustenta o critério de tomar o piso do 2º leilão como
preço de entrada na triagem.

**Limite:** o portal não declara a causa da saída. Arremate, suspensão e
retirada são indistinguíveis daqui, e o registro nunca supõe qual foi. Cinco
casos não são estatística — **um único lote que saia entre as duas datas derruba
a conclusão**.

### 6.6 A lei de preços do Leilão SFI, medida em 57 lotes

| Fator do **1º leilão** (preço ÷ avaliação) | Lotes |
|---|---|
| **1,000000 exato** | **51** |
| de 1,000037 a 1,084908 | 6 |

| Fator do **2º leilão** | Lotes |
|---|---|
| **0,600000 exato** | 33 |
| acima de 0,600000 (até 1,583840) | 24 |
| **abaixo de 0,600000** | **zero** |

> **1º leilão = o maior entre a avaliação e a dívida consolidada.**
> **2º leilão = o maior entre 60% da avaliação e a dívida consolidada.**

Uma fórmula com um piso explica todo o estoque: os 33 lotes parados em 0,600000
são os de dívida abaixo de 60% da avaliação; os 24 acima, inclusive o caso de
**desconto negativo a 1,583840**, são os de dívida acima disso.

**Ressalva legal que o novo agente não deve repetir mal.** Chamei os 0,600000 de
"piso legal" até 25/11, **e isso foi retificado**: pela redação original do art.
27 da Lei 9.514/1997 o mínimo legal é **a dívida e encargos**; onde a dívida é
menor, os 60% são **piso comercial da Caixa**. E há ponto em aberto: **a Lei
14.711/2023 alterou o § 2º do art. 27**, havendo ainda decisão do STJ (REsp
2.096.465/SP) no sentido de que, após essa lei, não se aceita no 2º leilão lance
inferior à metade da avaliação. **Não confirmei o texto vigente**, porque
`planalto.gov.br` não está na lista de domínios liberados. **Não cite o artigo a
partir de resumo de terceiro** — num dossiê que ela pode levar a juízo, isso é
pior que não citar. Nada do que se calculou depende disso: os números saem dos
preços publicados.

### 6.7 A escada da reoferta, e o preço tabelado

**Leilão SFI → Licitação Aberta → Venda Online.** Fracassado o certame, o imóvel
passa ao ativo da Caixa e é reofertado **com referência na avaliação**, e não
mais na dívida. Daí quedas grandes que **não são desconto concedido**: são troca
de referência.

Os fatores de reoferta **são tabelados**, idênticos à sexta decimal em lotes de
editais, cidades e tipos diferentes — contados em toda a série:

| Fator | Desconto | Lotes distintos |
|---|---|---|
| **0,637314** | 36,27% | **7** |
| **0,583884** | **41,61%** | 3 |
| 0,604413 | 39,56% | 1 |
| 0,621381 | 37,86% | 1 — único degrau observado |

Casos de reoferta medidos: `−32,00%` (Potecas, SFI 0,937203 → LA 0,637314),
`−63,13%` (Kobrasol, o lote do desconto negativo), `−22,67%` (Centro de
Palhoça), `−2,69%`, `0,00%` e `+0,42%` (renovação de edital).

**Não são preço de mercado: são parâmetro administrativo do vendedor.** Não
arrisque a fórmula que os produz; registre o fato, que é verificável.

### 6.8 A CONCLUSÃO DECISIVA — a espera não é alavanca

**O mandato, para 43,80 m² em Bela Vista avaliado em R$ 258.000, admite lance de
até R$ 100.541 — exige 61,0% de desconto. O melhor que a reoferta oferece é
41,61%.**

**A distância é de 19,4 pontos percentuais e não se fecha esperando.** Descer a
escada das modalidades leva o desconto de 40% a 41,6%, não a 61%.

E o único mecanismo pelo qual a espera produziria desconto está medido: **um
degrau de −2,50% em lote que permanece anunciado, após 61 dias de preço
inalterado** (lote comercial do Estreito, único caso em 142 coletas; o
`degraus.py` existe para apanhá-los). A esse passo, chegar aos 61% pediria
dezesseis degraus, **dois anos e oito meses**.

Restam **três alavancas, e só elas: a margem exigida, os custos fixos e o
capital.** A quarta — aguardar a reoferta — está descartada com número.

### 6.9 O R$/m² depende da banda de área

| Banda | Anúncios | R$/m² mediano |
|---|---|---|
| 42 a 49 m² | 13 | **R$ 5.913** |
| 50 a 62 m² | 12 | **R$ 5.333** |

**A unidade maior vende por 9,8% menos por metro quadrado.** O `planilha.py`
escolhe a banda pela área do lote, na montagem. Num lote de 55,98 m² a banda
errada daria margem de 23,0% e a correta dá 9,0% — **quatorze pontos
dependiam de qual coluna da mesma planilha se consultava**.

**Lição de método, a mais transferível do projeto:** o erro não era de cálculo
nem de fonte, era de **aderência da amostra ao objeto**. A mediana estava
correta e respondia a outra pergunta. Em perícia é o vício de tomar laudo de
imóvel semelhante por laudo do imóvel periciado.

### 6.10 Como os lotes saem da lista — agora n=25

| Constatação | n | Situação |
|---|---|---|
| Saída posterior ao certame | **19 de 21** | medida em 24/11 |
| **Nenhum saiu entre o 1º e o 2º leilão** | **15 de 15** (dos que chegaram ao 1º) | recontada em 28/11 |
| Licitação Aberta: saída em **`+1` dia** do certame único | **5 de 5** | medida em 24/11 |
| Leilão SFI: saída de `+5` a `+7` dias do 1º leilão (depois do 2º) | 15 | — |
| Saída **antes** do 1º certame | 3 de 21 | purgação, suspensão ou retirada |
| `+1` dia significa arremate | 3 de 4 não voltaram | **não se afirma — n pequeno** |

**Consequência prática:** o 2º leilão é o único momento de entrada que esta
praça oferece. O 1º pede a avaliação, e não há risco de o lote escapar entre as
duas datas.

**O `historico.py` imprime, em cada ausência, os dias que a separam do 1º
certame**, com alarme para ausência anterior ao certame — que é anomalia e pede
conferência na fonte.

### 6.11 A ausência em Venda Online não é saída, e tem hora do dia

| | |
|---|---|
| Ausências registradas em Venda Online | **12** |
| Lotes distintos envolvidos | 5 |
| Desses, quantos voltaram | **5** |
| **Saídas reais em Venda Online** | **zero** |

**Doze ausências, nenhuma saída.** Sem a regra, o histórico teria doze saídas
falsas contaminando a estatística de piso de arremate — que é o número que
calibra lance futuro. A regra nasceu de uma **retratação** em 02/10, por um
único caso.

E a ausência tem assinatura horária: **11 das 12 ocorreram na rodada das 19h**,
com as coletas equilibradas em 67 rodadas de cada turno. Por acaso, a chance
seria de 0,59%. **A busca da noite omite lote de Venda Online** — defeito
conhecido do portal, não movimento do mercado.

**Não tente substituir a quarentena por consulta direta à ficha.** Testado em
25/11: o `detalhe-imovel.asp` só devolve dados quando a busca da cidade, **na
mesma sessão**, registrou aquele lote; consultado por identificador isolado,
devolve a mesma página genérica de 25 KB para lote existente e para lote que
saiu de verdade. **O portal não tem consulta por identificador independente da
busca.** A quarentena não é paliativo: é o instrumento.

### 6.12 O placar de previsões — e a terceira categoria

**Quatorze previsões: onze confirmações, uma falhada, uma em aberto, uma NÃO
OBSERVÁVEL.**

A falhada (27/11) é informação: um lote previsto para sair em 08/12 saiu em
27/11, **antes do próprio 1º leilão** — a regra acerta o dia em que a janela se
fecha, não garante que a janela não seja interrompida. São duas perguntas, e só
a primeira tem resposta medida.

A **não observável** (05/12) é a lição de registro: cinco lotes deveriam ter
saído e o bloqueio impediu a coleta. **Previsão sem observação não é informação
de espécie alguma**, e lançá-la como acerto por confiança na regra, ou como erro
por escrúpulo, corromperia o placar nos dois sentidos. **Toda tabela de
resultados precisa de uma linha visível para "não apurado"** — quando ela não
existe, os casos não apurados se distribuem silenciosamente entre as outras duas
e a tabela perde valor probatório.

---

## 7. A rotina automática

Roda às **07h e 19h**, todos os dias, fuso de Brasília (cron `0 10,22 * * *` em
UTC). Entrega o `.xlsx` na conversa e comita na branch. **São onze passos**, com
os comandos exatos em `docs/rotina-varredura.md` — essa é a fonte, não este
documento.

**Scripts acrescentados depois de 28/09**, todos em
`.claude/skills/leilao-imoveis/scripts/`:

| Script | Para quê | Por que existe |
|---|---|---|
| `conferir_coleta.py` | acusa campo que esvaziou **em bloco** entre duas coletas | em 10/10 a Caixa retirou a ocupação de todos os lotes de uma vez: **campo que esvazia para todos é mudança na fonte, não fato do mercado** |
| `degraus.py` | variação de preço de lote que **permaneceu** sob a **mesma** modalidade | distingue degrau de **reoferta**, que é outra coisa e vive no `retornos.csv`; confundi-los superestimaria muito o desconto que a espera produz |
| `panorama.py` | conta o estoque por modalidade, pela versão mais recente de cada lote | a tabela feita à mão envelheceu sem parecer velha |

**Arquivos de registro em `dados/`:** `historico-saidas.csv` (25 saídas),
`ausencias-pendentes.csv` (quarentena), `ausencias-venda-online.csv` (12),
`retornos.csv` (7), `degraus-preco.csv` (1), `panorama-modalidade.csv`,
`rodadas-nao-entregues.csv` (21).

**Rodada não entregue é tabela, não seção.** Entra em
`dados/rodadas-nao-entregues.csv`; seção em prosa no `perfil-investidor.md` só
quando houver fato novo. Repetir a mesma prosa a cada doze horas é, no dossiê, o
mesmo vício que a rotina proíbe no resumo.

O resumo que acompanha tem **no máximo três linhas** e fala só do que **mudou**:
lote novo, preço que caiu, lote que saiu, certame a menos de 7 dias. **Se nada
mudou, é uma linha dizendo isso, e a planilha vai do mesmo jeito.** Movimento
inventado para justificar a rodada é pior que rodada silenciosa — e na prática a
maioria dos dias não tem movimento algum.

### A planilha

Seis abas: Leia-me, Premissas, Aprovados na triagem, Todos os lotes,
Comparáveis, Saíram da lista.

O desenho que importa: **as contas são fórmulas, não números cravados.** A aba
Premissas concentra os inputs (amarelo = a usuária edita) e as demais abas
referenciam aquelas células. Se a administradora informar que o condomínio
atrasado é R$ 4 mil e não R$ 12 mil, ela altera **uma célula** e margem, CTA,
lance máximo e veredicto dos três lotes se refazem. O lance também é editável,
para simular o certame.

Premissas atuais: comissão 5%, ITBI 3%, registro 1,2%, IPTU atrasado R$ 3.000,
condomínio atrasado R$ 12.000, consumo R$ 800, desocupação R$ 15.000, reforma
R$ 550/m², carrego R$ 559/mês, ciclo 12 meses, R$/m² 5.913, capital R$ 100.000,
entrada 100%.

---

## 8. Decisões em aberto

### 8.1 FGTS — é o que destrava ou enterra a praça-alvo

Está `A DEFINIR` no perfil e virou a variável decisiva: os três lotes de Bela
Vista **aceitam FGTS**. Se houver saldo, ele soma ao capital e refaz a conta
inteira. Se não houver, Bela Vista está fora de alcance neste ciclo e a varredura
passa a ser monitoramento.

Se houver saldo, conferir antes de qualquer lance: enquadramento (imóvel
residencial urbano, não ser proprietária de outro imóvel na região, três anos de
FGTS, teto do SFH) e, sobretudo, se o **prazo de liberação** cabe no prazo de
pagamento do edital — leilão costuma ter prazo curto demais para isso.

### 8.2 Tolerâncias

Ocupação e risco jurídico seguem `A DEFINIR`. A triagem roda com o padrão da
skill, não com o critério dela.

### 8.2-A Domínios de rede — duas liberações pedidas e não decididas

Pedi duas vezes e **o pedido de autorização foi fechado antes de lhe ser
apresentado**, porque a rodada seguinte da rotina disparou em cima dele. **Não é
recusa dela.** Os dois domínios, com a falta já documentada:

- **`challenges.cloudflare.com`** — é o verificador sem o qual
  `imoveis-sc.com.br` recusa a coleta de comparáveis. O domínio da fonte **já
  está liberado**; o que falta é o verificador, e sem ele nenhum navegador
  resolve o desafio. **Os comparáveis estão congelados em 23/09/2026** e toda
  margem calculada desde então repousa sobre referência que envelhece. **É a
  maior incerteza aberta do acompanhamento.**
- **`planalto.gov.br`** — para conferir o art. 27 da Lei 9.514/1997 no texto
  oficial, depois da alteração de 2023 (§6.6).

### 8.2-B O Centro de Palhoça está fora da praça-alvo — decisão dela

O lote `144441764402-0`, apartamento de 72,45 m² no **Centro de Palhoça**, a
36,3% de desconto, está na cidade-alvo e **fora da lista de bairros** do
mandato. A triagem o descarta por isso, e corretamente — mas o descarte é de
regra, não de mérito. **Incluir o Centro é decisão dela**, e enquanto não
houver, não se levantam comparáveis do bairro nem se precifica o lote: seria
responder a pergunta que ela não fez.

### 8.3 Bot de Telegram — a tarefa que provavelmente motivou este repasse

A usuária cogitou criar um bot. Foram apresentadas duas opções e **ela ainda não
escolheu**. A bifurcação muda custo, trabalho e onde a coisa roda:

**Opção A — o bot entrega a varredura.** Às 07h e 19h a planilha e o resumo
chegam no Telegram. Não usa IA nenhuma: é o script existente chamando a API do
Telegram no fim. Custo zero, sem servidor, ~20 linhas no `planilha.py` ou num
passo novo da rotina. **É a recomendada para começar.**

**Opção B — o bot conversa.** Ela pergunta "quanto posso dar de lance se o
condomínio for 4 mil?" e ele responde. Exige (i) chave da API da Anthropic, que
é produto separado e cobrado por uso — não é a assinatura do Claude dela; e
(ii) uma máquina ligada o tempo todo para escutar as mensagens, porque o
contêiner da nuvem é reciclado. O desktop dela serve (`docs/rodar-no-desktop.md`).

**Obstáculos e cuidados, para qualquer das duas:**

- `api.telegram.org` **está bloqueado** pela política de rede (403 no gateway).
  Precisa entrar na lista de domínios liberados antes de qualquer código, e a
  mudança só vale em sessão nova.
- O **token do bot é uma senha**: quem o tiver controla o bot. Não deve ser
  colado em conversa nem commitado. Lugar certo: variável de ambiente / secrets
  do ambiente. O código lê de lá.
- Na Opção B, autenticar por `chat_id` para que só ela fale com o bot. Um bot de
  Telegram aberto responde a qualquer pessoa que o encontre.
- Perguntar a ela se quer **as duas rodadas** ou **só quando houver movimento**.

---

## 9. Convenções de trabalho — o que a usuária espera

Estas não são preferências de estilo: são o contrato de confiança do projeto.

- **Nunca afirmar o que não se verificou.** Todo relatório encerra com o que
  **não** foi conferido. Até hoje: nenhuma matrícula foi lida, nenhum edital foi
  lido integralmente, nenhum débito foi confirmado, nenhuma vistoria foi feita,
  quem ocupa cada imóvel é desconhecido, os comparáveis são anúncios e não
  transações.
- **Distinguir estimativa de apuração.** "Estimativa" para as faixas de custo,
  "apurado" para o que foi medido nos comparáveis. É o que separa, num laudo, o
  que ela verificou do que presumiu.
- **Relatar impossibilidade com a causa e o substituto.** "Não foi possível"
  ≠ "não foi feito". Foi assim que se relatou o LibreOffice quebrado.
- **Corrigir em voz alta.** Quando uma leitura anterior se mostrou errada — como
  a de que Venda Online garantiria financiamento — a correção vem explícita, não
  por omissão.
- **Não inventar movimento.** Dia sem mudança é uma linha dizendo isso.
- Ela é contadora e perita: **pediu escrita em português culto formal**, e
  observações pontuais de redação aplicáveis a laudo e parecer são bem-vindas.

---

## 10. Primeiros passos sugeridos para quem assume

1. Ler `perfil-investidor.md` inteiro. É o mandato, e nada se decide sem ele.
   **Leia também as seções de 19/11 a 05/12**: são as que contêm as conclusões
   que mudaram a tese.
2. Ler `docs/rotina-varredura.md` — os onze passos com os comandos exatos.
3. **Conferir o estado do bloqueio antes de qualquer coisa:** uma requisição a
   `www.caixa.gov.br`. Se 403, a coleta está barrada e a rodada não se entrega —
   nunca mande a planilha anterior no lugar.
4. Se voltar a coletar: rodar uma varredura manual e conferir que o
   `conferir_coleta.py` sai sem acusar campo esvaziado e que o
   `conferir_planilha.py` acusa **0 erro**. Em 28/11 a coleta íntegra deu **47
   lotes e 11 aprovados**.
5. **Perguntar a ela sobre o FGTS.** Segue sendo a pergunta de maior valor em
   aberto, e os lotes de Bela Vista aceitam FGTS.
6. **Apresentar outra vez os dois domínios** (§8.2-A) num momento em que nada
   esteja agendado logo atrás — foi o que fez os dois pedidos anteriores
   morrerem.
7. Se o pedido for o bot: confirmar A ou B, liberar `api.telegram.org`, e pedir
   token e `chat_id` — o token por secrets, nunca por conversa.
8. Não mexer no `viabilidade.py` sem rodar `--exemplo` antes e depois. As
   fórmulas da planilha são conferidas contra a saída dele.

### O que **não** refazer — já foi tentado e falhou

| Tentativa | Resultado | Data |
|---|---|---|
| CSV estático por UF | antirrobô, 5 de 5 redirecionamentos | — |
| Playwright com o Chromium do ambiente, para os comparáveis | o desafio não carrega: `challenges.cloudflare.com` bloqueado | 05/10 |
| Fontes de preço **fechado** (IBGE, dados.gov.br, Receita, SINAPI, Prefeitura) | 403 de política em quatro, 504 em uma, TLS inválido na Prefeitura | 12/10 |
| Consulta à ficha por identificador isolado | devolve página genérica, indistinguível entre lote existente e lote que saiu | 25/11 |
| Reduzir o ritmo de requisições para destravar o 403 | não testa a hipótese: o 403 ocorre **na busca**, antes dos detalhes | 29/11 |
| LibreOffice para recalcular `.xlsx` | não carrega nem arquivo de duas células | — |

---

## Aviso

Material de apoio à decisão de investimento. Não é parecer jurídico nem
avaliação imobiliária. Antes de arrematar: edital integral, matrícula
atualizada, débito de condomínio por escrito e com data, e advogado.
