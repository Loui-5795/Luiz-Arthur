# Coletar os lotes da Caixa do seu próprio computador

## Por que isto é necessário

Desde **28/11/2026** a Caixa recusa, com erro HTTP 403, o endereço de rede do
servidor onde a varredura automática roda. A recusa vale para **todo o domínio
`caixa.gov.br`** — inclusive a página inicial do banco, que a rotina nunca
consultou. Não é possível destravá-la de lá, e não se contorna controle de quem
publica.

Do **seu** computador o endereço de rede é outro e, muito provavelmente, não
está barrado.

## O que este programa faz, e o que não faz

**Faz:** abre o portal da Caixa, lista os lotes de Palhoça, São José e
Florianópolis, abre a ficha de cada um e grava tudo num arquivo `.csv`.

**Não faz:** triagem, precificação nem planilha. Isso continua sendo feito no
nosso acompanhamento, a partir do `.csv` que a senhora enviar.

A divisão é esta: **seu computador faz só a parte que depende da sua rede.**

## Passo 1 — instalar o Python (uma vez só)

1. Abra <https://www.python.org/downloads/>
2. Clique no botão grande **Download Python**
3. Execute o arquivo baixado e, **na primeira tela, marque a caixinha
   `Add python.exe to PATH`** antes de clicar em *Install Now*

Essa caixinha é o único detalhe que importa. Sem ela, o Windows não encontra o
programa depois.

## Passo 2 — rodar a coleta

**No Windows:** dê um duplo clique em **`coletar.bat`**.

**No Mac ou Linux:** abra o Terminal na pasta e digite `python3 coletar.py`.

A janela vai mostrar o andamento, mais ou menos assim:

```
PALHOCA: procurando...
PALHOCA: 20 lotes na lista. Abrindo as fichas...
  [1/20] 08444402156901  BELA VISTA             144.000,00
  [2/20] 08444426596588  BARRA DO ARIRIU        138.000,00
  ...
```

Leva uns **três a quatro minutos** no total. A demora é de propósito: o programa
espera dois segundos entre cada ficha, para pedir devagar ao portal.

## Passo 3 — me enviar o arquivo

Ao terminar, o programa escreve na tela o nome do arquivo gravado — algo como
`caixa-2026-12-01-07h.csv`, na mesma pasta. **Mande esse arquivo no nosso
acompanhamento** e eu faço a triagem, a precificação e a planilha.

## Se algo der errado

| O que aparece na tela | O que significa |
|---|---|
| `pagina de erro da borda` ou `HTTP 403` | A Caixa está recusando também a sua rede. Avise-me: não há o que fazer do seu lado. |
| `a busca nao devolveu lote nenhum` | O portal não respondeu. Tente de novo em alguns minutos. |
| `SEM FICHA COMPLETA` em alguns lotes | O portal listou o lote e não entregou a ficha. **Mande o arquivo de todo modo** e mencione a mensagem. |
| `python nao e reconhecido` (Windows) | A caixinha `Add python.exe to PATH` não foi marcada na instalação. Reinstale marcando-a. |

**Em nenhuma hipótese** o programa grava arquivo pela metade: ou a ficha vem
completa, ou o lote é recusado e anunciado na tela. Arquivo parcial seria pior
que arquivo nenhum, porque a comparação com a coleta anterior leria a falta como
movimento do mercado.

## Uma observação sobre privacidade

O programa só lê páginas públicas do portal da Caixa. Não envia nada a lugar
algum, não guarda senha, não acessa outro site. O arquivo `.csv` fica no seu
computador até a senhora decidir mandá-lo.
