# Cooperativo: continuidade entre fases

Correção de 03/12/2026 para Total Meltdown USA, SLUS-00355.

## Falha reproduzida

Ao acionar o botão de saída de Hollywood, os dois jogadores executavam o fim
de fase, fechavam o link e voltavam ao menu. O bloco `80020694..800206ac`
considerava apenas a quantidade de jogadores: toda partida com dois
participantes seguia para a desconexão em `800206b0`.
[Registro antes da correção](analog/verification-transition-before.json).

Havia ainda uma segunda diferença em relação à campanha: Hollywood no menu
multiplayer era o índice 45, uma cópia em `EPISODE5/E5L2.PMP`. O próximo mapa
nessa lista é Launch Facility, e não Red Light District.

## Alteração

O fim de fase cooperativo agora usa o caminho nativo `enterlevel`, incluindo
reinicialização de comandos, carregamento e sincronização dos dois jogadores,
sem fechar o link. O modo de um jogador continua usando esse caminho; os dois
tipos de Dukematch mantêm o caminho anterior de encerramento.

Ao iniciar o cooperativo, as cópias multiplayer de fases da campanha são
convertidas para seus índices originais **antes** de montar o pacote de nova
partida. Ambos recebem a mesma fase e a progressão normal passa a valer.
As correspondências foram conferidas pelos nomes da tabela nativa:

| Seleção multiplayer | Índice multiplayer | Índice de campanha |
| --- | --- | --- |
| Hollywood Holocaust | 45 | 0 |
| Launch Facility | 46 | 5 |
| L.A. Rumble | 47 | 25 |
| Raw Meat | 48 | 22 |
| Red Light District | 49 | 1 |
| Lunatic Fringe | 50 | 21 |
| Death Row | 51 | 2 |
| Spaceport | 52 | 11 |
| Faces of Death | 53 | 39 |

Quirk of Fate, índice 44, é uma arena exclusiva e permanece no mapa original.
A conversão não se aplica a Dukematch nem a índices que já são da campanha.

## Implementação

[patch/coop_progression.py](patch/coop_progression.py) verifica as instruções
de origem e é usado pelos builds das duas variantes. A decisão usa o bit
inferior de `multimode | coop`: no PS1, multimode é 1 ou 2, e os tipos de jogo
são 0, 1 e 2. Isso distingue jogador único/cooperativo dos Dukematches dentro
do espaço original, respeitando os atrasos de leitura MIPS.

A normalização usa um helper de 64 bytes em `80093df4..80093e34`, substituindo
quatro stubs BIOS PAD referenciados somente pelas rotinas InitPAD sem chamadas
externas. O driver ativo usa InitTAP; seus stubs em `80093e34` e `80093e44`
foram preservados. O helper não depende de BSS, não altera o formato dos
pacotes e não ocupa o código dos controles.

## Validação

Duas instâncias carregaram os executáveis corrigidos. O teste iniciou Hollywood
pelo menu e completou as fases acionando os botões originais de saída.
Somente a aproximação ao botão foi abreviada, posicionando o jogador de teste
perto dele nas duas simulações. Nenhuma flag de conclusão foi forçada.

| Transição | Jogadores conectados ao chegar | Inimigos observados em cada instância |
| --- | --- | --- |
| Hollywood → Red Light District | 2 | 34 |
| Red Light District → Death Row | 2 | 37 |
| Death Row → Toxic Dump | 2 | 41 |

O trace confirmou `enterlevel`, a barreira de sincronização e o retorno à
partida, sem passar pela desconexão ou pelo menu.
[Duas primeiras transições](analog/verification-coop-progression.json) e
[terceira transição](analog/verification-coop-third-transition.json).
O teste está em [analog/verify_progression.py](analog/verify_progression.py).

Depois da terceira transição, os dois perfis de controle passaram nos testes
de movimento, giro, mira vertical e chute. A comparação em
[verification-network.json](analog/verification-network.json) registra os dois
jogadores no **mesmo tic da simulação**, evitando comparar alturas da água em
instantes diferentes. A leitura ocorre após a atualização nativa do mundo,
em `80023848`, usando `800b5e30` como relógio da simulação.

Durante uma espera em Death Row, o jogador de teste morreu na cadeira elétrica.
Os testes de movimento com esse jogador morto não foram considerados aprovação;
a conferência final foi realizada em Toxic Dump, após a terceira transição.

Uma campanha completa, saídas secretas e finais de episódio ainda não foram
percorridos integralmente. Backups antes desta alteração:
`duke_net_pre_coop_progression.exe` e `duke_net_dualshock_v4.exe`.
A correção anterior dos monstros continua incluída.

Os executáveis e as duas imagens de CD foram atualizados. A leitura do arquivo
do jogo de volta de cada CD coincide integralmente com o executável compilado.
O diff em cada variante é de **70 bytes**, limitado à decisão de transição,
ao desvio de normalização e aos 64 bytes do helper. Os controles e o driver de
transporte permanecem idênticos à versão anterior.
[Conferência dos arquivos entregues](analog/verification-progression-release.json).
