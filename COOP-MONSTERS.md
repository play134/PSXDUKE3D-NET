# Investigação: inimigos ausentes no cooperativo

Investigado e corrigido em 03/12/2026, em Duke Nukem: Total Meltdown USA, SLUS-00355.

## Correção aplicada

O início de partida agora prepara `monsters_off = (game_type != 1)`:
cooperativo recebe `0` (inimigos habilitados); Dukematch Spawn e Dukematch No
Spawn recebem `1`. O pacote nativo de nova partida transmite o resultado aos
dois jogadores. O padrão de dificuldade e as opções de reaparecimento foram
mantidos.

O bloco `8002d048..8002d064` foi reorganizado sem ocupar uma região nova.
A sequência respeita o atraso de leitura do R3000, mantém a inicialização
original de dificuldade e recompõe o cálculo de nível seguinte.
[patch/coop_monsters.py](patch/coop_monsters.py) verifica as instruções de
origem e é usado tanto pelo build do link quanto pelo build DualShock.

Em uma nova partida cooperativa de Hollywood Holocaust, iniciada pelo menu,
ambas as instâncias receberam `monsters_off = 0` e criaram os mesmos **20
inimigos** com tamanho visível, vida positiva e status de ator ativo/adormecido.
Registro: [analog/verification-coop-fixed.json](analog/verification-coop-fixed.json).
Os testes de movimento, giro, mira vertical e chute sincronizado também passaram
com inimigos habilitados: [analog/verification-network.json](analog/verification-network.json).

Dukematch Spawn e No Spawn foram iniciados em Hollywood Holocaust, com dois
jogadores em cada teste: ambos receberam `monsters_off = 1` e não passaram
pelo caminho de criação dos inimigos habilitados observado no cooperativo.
Registros: [Spawn](analog/verification-mode-0.json) e
[No Spawn](analog/verification-mode-2.json).

Na primeira correção, em relação aos executáveis imediatamente anteriores, apenas **24 bytes** do
bloco de início de partida mudaram nas duas variantes. Os controles MODERN/Vita,
NUKEM2 e o regulador de sensibilidade continuam iguais.
[Comparação dos executáveis](analog/verification-coop-diff.json).

Backups: `duke_net_pre_coop_monsters.exe` e `duke_net_dualshock_v3.exe`.
Uma atualização posterior corrige também a
[continuidade entre fases](COOP-PROGRESSION.md).
O registro a seguir preserva o diagnóstico e as observações **anteriores à
correção**. Uma campanha cooperativa completa, incluindo mortes e transições
entre fases, ainda não foi validada.

## Causa encontrada

O início de qualquer partida multiplayer força a opção interna de desativação
dos monstros para `1`, inclusive quando GAME TYPE é COOPERATIVE PLAY.
O carregamento da fase mantém esse valor e as rotinas de criação dos inimigos
zeram suas dimensões, retirando-os da lista de atores ativos.

A alteração anterior que liberou COOPERATIVE PLAY no menu mudou apenas o ciclo
de tipos de partida de `0 → 2 → 0` para `0 → 1 → 2 → 0`. Ela não adaptou essa
configuração de início de partida, herdada do Dukematch original.

## Evidências no executável

Os nomes `monsters_off` e `m_monsters_off` abaixo são nomes descritivos inferidos
do uso das variáveis e da correspondência com o código Duke3D publicado.
Os endereços e instruções foram conferidos diretamente no executável PS1.

| Etapa | Endereço | Comportamento observado |
| --- | --- | --- |
| Entrada no menu multiplayer | `8002dca4` | Grava `1` na configuração pendente `800b53c8`. |
| Início da partida | `8002d048..8002d058` | Carrega `1` e volta a gravá-lo em `800b53c8`, sem consultar o tipo de jogo. |
| Pacote de nova partida | `8002d130`, `8002d17c` | Lê esse valor e o coloca no byte 4 do pacote tipo 5, em `800ef0d8`. |
| Recepção do pacote | `80012110`, `80012118` | Copia o byte recebido para as configurações ativa e pendente. |
| Entrada na fase | `800331ec`, `8003322c` | Copia `800b53c8` para a opção ativa `800b53b0`. |
| Criação dos inimigos | `8001bddc..8001be04` | Se `800b53b0 == 1`, zera os bytes de tamanho do sprite (`+20`, `+21`) e segue para mudança de status com valor 5. |
| Atores definidos por script | `8001a358..8001a380` | Aplica a mesma supressão quando essa opção vale `1`. |

O tipo pendente está em `800b5328`; o ativo, em `800b532c`. O valor `1` é
cooperativo. O pacote transmite o tipo no byte 8, separadamente do byte 4
que desativa os monstros. Assim, os dois jogadores podem receber corretamente
o modo cooperativo e, ao mesmo tempo, receber monstros desativados.

Esses trechos de início e supressão continuam iguais em `orig.exe`,
`duke_net.exe` e no executável DualShock desta atualização.

Como referência de interpretação, o [código Duke3D mantido pelo JFDuke3D](https://github.com/jonof/jfduke3d/blob/master/src/game.c)
usa o byte 4 do pacote tipo 5 para `monsters_off` e também zera `xrepeat` e
`yrepeat`, mudando o status do sprite para 5, quando essa opção está ativa.
A conclusão acima foi conferida no binário PS1, não apenas nessa referência.

## Confirmação em uma partida real

Duas instâncias locais conectaram pelo link e iniciaram **COOPERATIVE PLAY em
Hollywood Holocaust**, selecionado pelo próprio menu. Depois do carregamento,
uma leitura da memória registrou:

| Estado | Instância 8192 | Instância 8193 |
| --- | --- | --- |
| Jogadores conectados | 2 | 2 |
| Tipo de jogo ativo | 1 (cooperativo) | 1 (cooperativo) |
| Desativar monstros, pendente | 1 | 1 |
| Desativar monstros, ativo | 1 | 1 |
| Dificuldade interna | 1 | 1 |

Registro: [analog/verification-coop-monsters.json](analog/verification-coop-monsters.json).
Imagem da seleção: [Hollywood no menu](analog/coop-hollywood-menu.png).
Imagem em jogo: [cooperativo carregado](analog/coop-game-8193.png).
As opções de monstros não foram modificadas durante a observação.

## Escopo e trabalho futuro registrados antes da correção

Nenhum código do cooperativo, dificuldade, criação de inimigos ou configuração
de monstros foi alterado. A troca MODERN/NUKEM2 mudou somente a região do
mapeador de controle: [comparação com a versão anterior](analog/verification-layout-diff.json).

Uma futura correção deverá distinguir cooperativo de Dukematch ao preparar
as opções de nova partida, mantendo os dois jogadores com a mesma configuração.
Também será necessário conferir dificuldade e reaparecimento de entidades:
o mesmo caminho força dificuldade interna 1 e prepara outras opções de rede.
Ainda não foi validado o comportamento da IA, dano, mortes e transições de fase
com inimigos habilitados em cooperativo; esta investigação não garante que a
mudança dessa opção, sozinha, complete todo o suporte ao modo.
