# Rotina da varredura — o que roda às 07h e às 19h

Rotina fixa. Quem executa é o agente; este arquivo existe para que toda rodada
saia igual e para que você possa conferir o que foi feito.

## Cadência

| | |
|---|---|
| Horário | **07h00 e 19h00**, todos os dias |
| Fuso | Horário de Brasília (UTC−3) — cron em UTC: `0 10,22 * * *` |
| Entrega | Um `.xlsx` enviado **nesta conversa**, com aviso de que está pronto |
| Branch | `claude/venda-imoveis-caixa-access-22lqqc` |

## Antes de começar: o contêiner reinicia e perde bibliotecas

Em 16/10/2026 a planilha falhou com `ModuleNotFoundError: openpyxl` depois de um
reinício do contêiner. **E `pip install openpyxl` não resolve**: neste ambiente o
`pip` serve o Python 3.13 e o `python3` é o 3.11, de modo que o pacote é
instalado onde o interpretador não o vê. Use sempre o módulo do interpretador
corrente:

```bash
python3 -m pip install --quiet openpyxl
```

## O contêiner também pode voltar a um commit antigo

Em 15/11/2026, à noite, o contêiner foi reconstruído e o repositório local
reapareceu em **09f41ad**, commit de setembro, com `dados/` e `planilhas/`
praticamente vazios. Nada se perdeu, porque o remoto estava íntegro — mas quem
rodasse a varredura sem olhar o commit compararia a coleta de hoje com a de
setembro e leria a praça inteira como novidade.

**Antes de coletar, conferir que o local está na altura do remoto:**

```bash
git fetch origin claude/venda-imoveis-caixa-access-22lqqc
git merge --ff-only origin/claude/venda-imoveis-caixa-access-22lqqc
```

O `--ff-only` é a garantia: se houvesse trabalho local ainda não enviado, o
comando falharia em vez de descartá-lo. Confirme-se antes, com
`git merge-base --is-ancestor HEAD origin/<branch>`, que o local é apenas
antigo, e não divergente.

## Os onze passos

1. **Ler `perfil-investidor.md`.** Praça-alvo, cortes, tolerâncias e capital saem
   de lá — nunca de memória. Parâmetro em `A DEFINIR` roda com o padrão da skill
   e é registrado como pendência no resumo.

2. **Coletar o estoque da Caixa.**
   **Uma cidade por arquivo.** O coletor é tudo-ou-nada por execução: se um lote
   não vier completo, ele não grava nada e sai com código 2. Juntar cidades numa
   só chamada faz a instabilidade de uma descartar o trabalho das outras.
   ```bash
   S=.claude/skills/leilao-imoveis/scripts
   python3 $S/coletar_portal.py SC 8761:PALHOCA        dados/caixa-palhoca-AAAA-MM-DD-HHh.csv
   python3 $S/coletar_portal.py SC 8873:SAO_JOSE       dados/caixa-saojose-AAAA-MM-DD-HHh.csv
   python3 $S/coletar_portal.py SC 8621:FLORIANOPOLIS  dados/caixa-floripa-AAAA-MM-DD-HHh.csv
   ```
   Depois concatena-se o 2º anel em `caixa-anel2-...csv` e tudo em
   `caixa-lotes-...csv`, que é o arquivo do diff e da planilha.

   O download estático por UF continua barrado pelo antirrobô do portal; a coleta
   vai pelos endpoints POST do formulário de busca.

   **Nunca aceitar coleta parcial.** Desde 04/10/2026 o coletor exige bairro,
   preço, avaliação e área privativa em cada lote, repete a página de detalhe até
   quatro vezes, **repete também a busca da cidade até quatro vezes quando ela
   volta vazia** — o portal responde 200 com zero lotes de forma intermitente — e
   **falha em voz alta** se um lote não completar ou se a busca não se recuperar. Antes dessa correção ele gravava a linha em
   branco, o lote entrava na planilha sem bairro nem preço, a triagem o
   descartava como `fora_do_bairro` e o diff lia a lista encurtada como saída.
   Código de saída 2 significa **refazer**, nunca seguir com o que veio.

   **Se o esquema do coletor mudar no meio da rodada, juntar por NOME.** Em
   29/10/2026 a correção do coletor acrescentou a coluna `Area do terreno`
   depois de Palhoça e Florianópolis já estarem coletadas. Concatenar com
   `tail -n +2` desalinharia os campos de quem tem uma coluna a menos, sem
   erro algum à vista — o CSV ficaria bem formado e com os dados trocados de
   lugar. Nesse caso a junção se faz em Python, pelo nome das colunas, com a
   ordem do esquema completo.

3. **Conferir a coleta contra a anterior**, antes de triar.
   ```bash
   python3 .claude/skills/leilao-imoveis/scripts/conferir_coleta.py \
     --anterior dados/caixa-lotes-<rodada anterior>.csv \
     --atual dados/caixa-lotes-AAAA-MM-DD-HHh.csv
   ```
   Acusa campo que esvaziou em bloco e sai com erro. **Campo que esvazia para
   todos os lotes de uma vez é mudança na fonte, não fato do mercado** — em
   10/10/2026 a Caixa retirou a situação de ocupação de todos os dezessete
   lotes. Erro aqui significa **ir olhar a página da fonte**, nunca seguir com a
   coleta.

4. **Triar com os cortes do mandato.**
   ```bash
   python3 .claude/skills/leilao-imoveis/scripts/triagem.py dados/lotes.csv \
     --uf SC --cidade PALHOCA --desconto-min 25 \
     --bairros "BELA VISTA" "PEDRA BRANCA" "PASSA VINTE" "ARIRIU" \
               "JARDIM ELDORADO" "PONTE DO IMARUIM" "CAMINHO NOVO" \
     --pipeline pipeline.csv
   ```

5. **Registrar quem saiu da lista.**
   ```bash
   python3 .claude/skills/leilao-imoveis/scripts/historico.py \
     --anterior dados/caixa-lotes-<rodada anterior>.csv \
     --atual dados/caixa-lotes-AAAA-MM-DD-HHh.csv \
     --historico dados/historico-saidas.csv \
     --quarentena dados/ausencias-pendentes.csv --data DD/MM/AAAA
   ```
   O `triagem.py` reescreve o `pipeline.csv` a partir da lista corrente, então
   lote que sai do portal sumiria sem deixar rastro. É justamente esse o dado
   que calibra lance futuro. O portal **não declara a causa da saída** — o
   registro guarda o fato observado e nunca supõe arremate.

   Desde 24/11/2026 o script imprime, para cada ausência, **quantos dias a
   separam do 1º certame do lote**. Medido sobre as vinte e uma saídas: dezenove
   ocorreram depois do certame; em Leilão SFI a baixa vem de `+5` a `+7` dias do
   1º leilão (isto é, depois do 2º) e em Licitação Aberta vem em `+1` dia, em
   cinco casos de cinco. Ausência **antes** do certame é anomalia e pede
   conferência na fonte; lote de Licitação Aberta que **permanece** dois dias
   após o certame, também. E `+1` dia não significa arremate: três de quatro
   lotes não voltaram, mas um voltou em cinco dias como Venda Online.

   **A regra das duas rodadas é obrigatória.** O `--quarentena` a aplica: a
   primeira ausência não vale saída, fica pendente; confirma-se quando o lote
   falta em duas rodadas consecutivas. Reaparecendo, sai da quarentena sem ter
   sujado o histórico. A regra nasceu de uma retratação — em 02/10/2026 um lote
   de Venda Online foi registrado como saída e reapareceu intacto na rodada
   seguinte. **Nunca rodar o `historico.py` sem o `--quarentena`**, e passar o
   mesmo arquivo ao `planilha.py`, que declara as pendências na aba de saídas.

6. **Medir os degraus de preço** de quem permaneceu na lista.
   ```bash
   python3 .claude/skills/leilao-imoveis/scripts/degraus.py \
     --dados dados --saida dados/degraus-preco.csv
   ```
   Registra variação de preço de lote que **ficou** na lista sob a **mesma
   modalidade** — o que é coisa distinta da reoferta, que pertence ao
   `retornos.csv`. Criado em 23/11/2026, quando um lote em Venda Online baixou
   exatamente 2,5% após sessenta e um dias de preço inalterado. Esse degrau é o
   único mecanismo conhecido pelo qual a espera produz desconto, e medir sua
   cadência é o que diz se ela serve de alavanca. Achado por comparação manual
   naquela rodada; o script existe para que não dependa disso.

7. **Recalcular o panorama de modalidade**, nunca atualizá-lo de memória.
   ```bash
   python3 .claude/skills/leilao-imoveis/scripts/panorama.py \
     --dados dados --saida dados/panorama-modalidade.csv
   ```
   Lê todas as coletas já gravadas, conta cada lote uma única vez e imprime a
   tabela pronta para o `perfil-investidor.md`, além de listar os lotes que
   aceitam financiamento. Existe porque a tabela feita à mão envelheceu sem
   parecer velha: registrava zero financiamentos em Leilão SFI quando o estoque
   já trazia um. **Se a tabela do perfil divergir da saída do script, o script
   está certo.**

8. **Precificar os aprovados** com `scripts/viabilidade.py`, usando o VVR do
   perfil (`área privativa × R$/m² da banda × 0,88`).

9. **Atualizar os comparáveis de mercado** se o levantamento tiver **7 dias ou
   mais**. Menos que isso, reaproveita — anúncio não muda de manhã para a noite,
   e refazer a cada 12 horas só gasta requisição.
   ```bash
   python3 .claude/skills/leilao-imoveis/scripts/comparaveis.py \
     --cidade palhoca --bairro bela-vista --banda 42-49 \
     --saida dados/comparaveis-bela-vista-AAAA-MM-DD.csv
   ```
   Depois: atualizar o R$/m² da banda e o condomínio mediano na premissa do
   `planilha.py`, acrescentar a linha à série histórica do `perfil-investidor.md`
   e **avisar no resumo** que o VVR mudou por causa do mercado, e não por
   movimento no portal — senão a usuária confunde as duas coisas.

10. **Gerar e conferir a planilha.**
   ```bash
   python3 .claude/skills/leilao-imoveis/scripts/planilha.py \
     --lotes dados/caixa-lotes-AAAA-MM-DD.csv \
     --comparaveis dados/comparaveis-bela-vista-AAAA-MM-DD.csv \
     --historico dados/historico-saidas.csv \
     --quarentena dados/ausencias-pendentes.csv \
     --pipeline pipeline.csv --saida planilhas/varredura-AAAA-MM-DD-HHh.xlsx
   python3 .claude/skills/leilao-imoveis/scripts/conferir_planilha.py \
     planilhas/varredura-AAAA-MM-DD-HHh.xlsx
   ```
   O `conferir_planilha.py` avalia as fórmulas como estão gravadas no arquivo.
   O recálculo canônico seria o LibreOffice, que neste ambiente não carrega nem
   um arquivo trivial. **Nenhuma planilha se entrega com célula em erro.**

11. **Entregar:** enviar o `.xlsx` na conversa, escrever um resumo curto do que
   **mudou** desde a rodada anterior, e comitar tudo na branch designada.

## O resumo que acompanha a planilha

Três linhas, no máximo. O que interessa é a **diferença**:

- lote novo na praça-alvo;
- preço que caiu (2º leilão costuma entrar sete dias depois do 1º);
- lote que saiu da lista (arrematado, suspenso ou adiado);
- certame a menos de 7 dias — aí o aviso vem em primeiro lugar, porque
  habilitação em plataforma de leiloeiro exige cadastro prévio.

**Se nada mudou, o resumo é uma linha dizendo isso.** A planilha vai junto de
qualquer forma. Movimento inventado para justificar a rodada é pior que rodada
silenciosa.

## Nunca canalizar a coleta por `grep` em segundo plano

Em 22/11/2026, à noite, a coleta rodou em segundo plano com a saída canalizada
por `grep -E "gravado|FALHA|exit="`. O processo foi interrompido ao atingir o
limite de tempo, e **o arquivo de saída veio vazio** — não porque o coletor
nada dissesse, mas porque o `grep` retém a saída em buffer quando não escreve
num terminal, e nada foi descarregado antes da interrupção. Perdeu-se a única
prova de onde a coleta havia parado.

Em segundo plano, **a coleta escreve direto no arquivo de saída, sem pipe**. A
filtragem se faz depois, lendo o arquivo.

## Quando a rodada falha

A varredura depende de dois domínios liberados na política de rede do ambiente:
`caixa.gov.br` (o estoque) e `imoveis-sc.com.br` (os comparáveis). Se algum sair
da lista, ou se o antirrobô do portal apertar, a rodada avisa o que falhou e
entrega a planilha com o que conseguiu — nunca finge que coletou.

Lista de domínios e como editá-la: `docs/liberar-rede.md`.

## Falha da fonte: distinguir ausência de resposta de resposta errada

Desde 23/11/2026 o coletor reconhece a página de erro da borda (Azion, *Server
Error*) e a recusa. Antes disso, qualquer resposta com mais de 50 caracteres
passava como válida — e uma página de erro de 10 KB teria sido lida como ficha
de imóvel, gerando linhas de campos vazios que o diff leria como alteração do
mercado.

Regra geral, aplicável a qualquer fonte nova: **o teste de validade da resposta
verifica identidade, não tamanho.** Procure no corpo uma marca do conteúdo
esperado, não a mera existência de texto.

O tempo-limite de cada requisição é de **120 segundos**, igual ao da borda do
portal. Abaixo disso, lentidão do servidor é classificada como falha.

Ao reportar uma rodada perdida, cite o **código de estado HTTP** e a origem da
página de erro. "Não voltou nada" é diagnóstico pobre; "HTTP 504 da borda, com
página de erro da Azion" diz de quem é o problema.

## Ausência de Venda Online na rodada das 19h é defeito de listagem

Medido em 25/11/2026 sobre onze ausências de lote em Venda Online: **dez
ocorreram na rodada das 19h e uma na das 07h**, com as coletas equilibradas em
sessenta e sete rodadas de cada horário. Por acaso, a chance de dez ou mais
caírem à noite seria de 0,59%. Dos cinco lotes já ausentes alguma vez, **os cinco
estão na lista**: onze ausências, **nenhuma saída real**.

Portanto: lote de Venda Online que falta numa rodada das 19h deve ser lido, por
padrão, como **omissão da busca**, não como movimento do vendedor. O registro
segue indo para `ausencias-venda-online.csv`, e nunca para o histórico de saídas.

**Não se tente substituir a quarentena por consulta direta à página de detalhe.**
Testado em 25/11/2026: o endpoint `detalhe-imovel.asp` só devolve a ficha quando
a busca da cidade, na mesma sessão, registrou aquele lote. Consultado por
identificador isolado, devolve a página genérica de ~25 KB — idêntica para lote
existente e para lote que saiu de verdade. O portal não tem consulta por
identificador independente da busca, e por isso a ausência na busca é a única
informação disponível.

## Os dois modos de falha do portal, e como distingui-los

Desde 28/11/2026 o coletor nomeia o motivo da busca vazia, em vez de supor.
Os modos já observados:

| Código | Página | Diagnóstico | Comportamento |
|---|---|---|---|
| **504** | erro da borda (Azion) | origem da Caixa não responde | passa sozinho; esperar |
| **403** | erro da borda (Azion) | bot manager barrando a consulta | política de quem publica |
| **302** | redireciona | sessão não aquecida ou validador antirrobô | reaquecer e repetir |
| **200** | resposta válida, zero lote | **praça vazia de fato** | registrar como estoque zero |

A mensagem de falha reproduz o motivo da última tentativa, e quando a resposta
vem válida e sem lote algum diz expressamente que isto é praça vazia, não
bloqueio. **Rodada com 403 ou 504 não se entrega**, e não se manda a planilha
anterior no lugar.

## Diante de 403, pedir menos — nunca contornar

Em 28 e 29/11/2026 o portal respondeu 403 em duas rodadas seguidas. A rotina
pede cerca de 53 requisições por rodada e 106 por dia, e aquela semana teve
medições extras de diagnóstico acima disso.

Conduta fixada: **a pausa entre páginas de detalhe é de 2,0 segundos**
(`PAUSA_ENTRE_LOTES` no coletor), e as medições de diagnóstico se fazem com
parcimônia, só quando houver pergunta que as exija. Diante de 403 **não se
insiste no mesmo ritmo e não se procura contornar o controle de quem publica** —
o dado é público e oferecido pela Caixa; consumi-lo com voracidade é que não se
faz.

Se o 403 persistir com o ritmo reduzido, a causa não é o volume, e a rodada se
reporta como não entregue, com o código de estado medido.

## Antes de supor a causa de um bloqueio, consultar um host vizinho

Em 30/11/2026, ao quarto dia de 403, uma única requisição a `www.caixa.gov.br`
— host que a rotina nunca pediu — devolveu o mesmo 403 com a mesma página de
erro da Azion. **O bloqueio era da borda da Caixa contra o endereço de saída do
ambiente, em todo o domínio**, e não do endpoint de busca nem do volume de
pedidos da rotina.

Regra que fica: diante de bloqueio, **a primeira medição é num host vizinho que
a rotina não usa**. Ela custa uma requisição e separa de uma vez "bloquearam o
que eu faço" de "bloquearam quem eu sou". Só depois valem as hipóteses sobre
ritmo, cabeçalhos ou endpoint.

**Nunca contornar**: não se troca identificação, não se varia origem, não se
procura rota alternativa — seja o dado público ou não. Reporta-se o bloqueio e
oferecem-se as alternativas legítimas (esperar, coletar de outra rede, consulta
manual).

## Rodada não entregue: tabela, não seção

Toda rodada perdida entra em `dados/rodadas-nao-entregues.csv` (data, turno,
causa, código HTTP, origem da falha, observação). **Seção em prosa no
`perfil-investidor.md` só quando houver fato novo** — causa inédita, medição que
discrimina, retificação. Repetir a mesma prosa a cada doze horas é, no dossiê, o
mesmo vício que a rotina proíbe no resumo: ocupar espaço de conclusão com
repetição de estado.

**Nunca escrever CSV à mão.** Em 01/12/2026 esta própria tabela saiu com ponto e
vírgula dentro do campo de observação — o separador de colunas —, e três das nove
linhas ficaram com campos a mais, num arquivo que continuava bem formado aos
olhos: o leitor de CSV não reclama, só distribui os dados nas colunas erradas.
Usar `csv.writer`, que escapa o separador sozinho, e conferir a contagem de
campos de cada linha.

## Sentinela de bloqueio: use o endpoint que se precisa, não um vizinho

Em 10/12/2026 a página inicial da Caixa, que eu vinha usando como sentinela,
passou de **403 para 302** — e eu li isso como sinal de que o bloqueio havia
caído. **Não havia:** o `carregaPesquisaImoveis.asp` continuava em 403 na mesma
hora. O 302 era redirecionamento daquela página, que nada diz sobre a recusa.

**Duas perguntas distintas, dois instrumentos distintos:**

| Pergunta | Instrumento |
|---|---|
| *"Bloquearam o que eu faço ou quem eu sou?"* | **host vizinho** que a rotina não usa — uma requisição, resposta definitiva |
| *"O bloqueio caiu?"* | **o endpoint de que se precisa**, e nenhum outro |

A primeira se responde **uma vez**, no diagnóstico. A segunda se repete a cada
rodada, e aí **só o alvo serve de sentinela** — qualquer substituto pode mudar
de comportamento por razão própria e produzir falso positivo.

**Regra geral:** sentinela que não é o próprio objeto precisa ser validada
contra ele antes de merecer confiança. Sentinela nunca validada é suposição com
aparência de medida.
