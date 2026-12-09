# DUKE-NET: controle moderno com DualShock

Protótipo para Duke Nukem: Total Meltdown USA, SLUS-00355. Combina o
multiplayer já existente com duas alavancas proporcionais e mira vertical livre.

Atualização de 03/12/2026: regulador de sensibilidade **TURN SPEED de 1 a 10**
e perfil inspirado no Vita em **MODERN**, quando o modo analógico está ligado.
O perfil que antes estava em MODERN passou para **NUKEM2**.
O início do cooperativo também foi corrigido para habilitar os monstros;
veja [o diagnóstico e a validação](../COOP-MONSTERS.md).
O [avanço entre fases](../COOP-PROGRESSION.md) mantém a conexão e segue a campanha,
em vez de voltar ao menu após cada saída.

## Arquivos para jogar

* Executável: `../duke_net_dualshock.exe`.
* CD: `../cd_dualshock/d.cue`, acompanhado dos quatro arquivos `.bin` da pasta.
* A versão anterior do controle ficou em `../duke_net_dualshock_v1.exe`.
  `../duke_net_dualshock_v2.exe` preserva os perfis antes desta troca.
  `../duke_net_dualshock_v3.exe` preserva a versão anterior à correção do cooperativo.
  `../duke_net_dualshock_v4.exe` preserva a versão anterior à correção de progressão.
  O executável multiplayer com controle original continua em `../duke_net.exe`.

No controle, ligue o modo **ANALOG**. Nas opções do jogo, escolha
**CONTROL LAYOUT: MODERN** (perfil Vita, substitui NUKEM1) ou **NUKEM2**.
DOOMED continua com os controles originais. Com controle digital, MODERN usa
o comportamento original de NUKEM1 e NUKEM2 mantém seu mapa digital original.
Os dois perfis analógicos podem jogar juntos em rede.

## Sensibilidade pelo menu

Em **OPTIONS → TURN SPEED**, selecione a linha com o direcional e pressione
**X** para avançar entre **1 e 10**; depois de 10, volta para 1. Use Triângulo
para voltar ao menu anterior.

* **1:** mira mais lenta; **10:** velocidade máxima da primeira versão.
* **Padrão: 3/10**, com aproximadamente 30% da velocidade máxima de giro.
* O ajuste atua nos dois eixos da alavanca direita, nos perfis MODERN e NUKEM2.
  A velocidade de deslocamento da alavanca esquerda não muda.
* O valor usa o mesmo byte de configuração que o jogo já inclui nos saves.
  Não há um novo arquivo de configuração nem gravação automática adicionada.
  Um save antigo pode restaurar 1, 2 ou 3; confira o nível após carregá-lo.

No jogo original, TURN SPEED era FAST/MEDIUM/SLOW e mudava a velocidade final
do giro digital, após sua aceleração inicial. A primeira versão deste patch
usava velocidades analógicas fixas, por isso a opção não afetava a alavanca.
Agora o giro digital também acompanha a escala crescente de 1 a 10.

As pequenas variações verticais são acumuladas antes de virar comandos inteiros,
para que o nível 1 ainda responda a inclinações parciais da alavanca.

## Perfil NUKEM2 com modo ANALOG ligado (antigo MODERN)

| Controle | Ação |
| --- | --- |
| Alavanca esquerda | Andar e deslocar lateralmente |
| Alavanca direita | Virar e mirar para cima/baixo |
| R2 | Atirar |
| L1 ou X | Pular |
| L2 ou Círculo | Agachar |
| Quadrado | Abrir portas, acionar interruptores etc. |
| R1 / Triângulo | Próxima arma / arma anterior |
| L3, segurado | Correr |
| R3 | Centralizar a mira |
| Direcional esquerda/direita | Selecionar item |
| Direcional cima | Usar item |
| Direcional baixo | Usar kit médico |
| Start / Select | Funções originais de pausa e menu/mapa |

## Perfil MODERN com modo ANALOG ligado (inspirado no Vita)

| Controle | Ação |
| --- | --- |
| Alavanca esquerda / direita | Movimento / mira livre |
| **R1** | **Atirar** |
| **L1** | **Chute rápido**, mantendo a arma equipada |
| X | Pular |
| Triângulo | Agachar |
| Quadrado | Abrir/usar |
| Círculo | Usar o item selecionado |
| L2 / R2 | Arma anterior / próxima arma |
| Direcional esquerda/direita | Selecionar item |
| Direcional baixo ou L3, segurado | Correr |
| Direcional cima | Kit médico |
| R3 | Centralizar a mira |
| Start / Select | Funções originais de pausa e menu/mapa |

É uma adaptação ao DualShock: os gatilhos L2/R2 fazem a troca de armas que
dependia da tela de toque no portátil. R1 e L1 podem ser usados simultaneamente.

A zona morta padrão é 16 de 128 unidades (12,5%). A mira combina resposta linear
e quadrática para dar mais precisão perto do centro. A posição vertical fica
onde o jogador deixou a mira. Os limites verticais do motor foram mantidos.

## Compilar e ajustar

Psy-Q em `C:\psyq\bin`, Python 3 e o `duke_net.exe` atual são necessários.
Execute no PowerShell:

```powershell
cd Z:\Claude\DUKE-NET\analog
.\build.ps1
# Exemplo de ajuste:
.\build.ps1 -Deadzone 20 -YawSpeed 60 -PitchSpeed 6 -InvertY
```

`-YawSpeed` e `-PitchSpeed` definem os limites máximos do nível 10;
o regulador do menu aplica a escala em tempo de execução. A inversão vertical
continua sendo uma opção de compilação. `tuning.json` registra esses limites.
A velocidade de deslocamento pode ser ajustada com `-MoveSpeed` (1–90).
A tela de opções ainda exibe as ilustrações originais de NUKEM1/NUKEM2;
os mapas efetivos são os das tabelas acima.

Para gerar novamente o CD após ajustar o executável:

```powershell
python ..\tools\inject_exe.py ..\cd_patched\d.cue ..\cd_dualshock SLUS_003.55 ..\duke_net_dualshock.exe
```

## Implementação

* O driver original `InitTAP` já recebe relatórios `00 73` com RX, RY, LX e LY.
  O patch envolve as três chamadas de `CONTROL_GetInput` (`8008d608`), sem
  substituir a leitura de hardware.
* O byte `800b5401` contém o nível 0..9, exibido como 1..10. O menu mantém
  seu mecanismo de seleção original, com limite ampliado e números no lugar
  dos três nomes. O boot define nível 3 antes de carregar eventual save.
* `axis.c` aplica a escala aos eixos de mira e guarda apenas um resto fracionário
  local de pitch. Esse estado fica em dados inicializados dentro da região do
  patch; somente os comandos finais seguem para a simulação e para a rede.
* A estrutura de saída tem seis inteiros. `dx` alimenta deslocamento lateral,
  `dz` movimento para frente/trás, `dyaw` giro e `dpitch` a mira vertical.
* A rotina de simulação em `80061130` foi adaptada: quando o bit 23 do comando
  sincronizado está ativo, aplica a variação vertical do **respectivo jogador**.
  Esse byte já existe no FIFO e no protocolo do jogo. Sem o bit, segue o caminho
  original. Nenhuma leitura direta do controle local foi inserida na simulação.
* Foi necessário corrigir um defeito original em `80013178`: ao serializar uma
  mudança de mira vertical, o encoder gravava o byte sem avançar o cursor.
  Isso fazia o próximo dado sobrescrever a mira. O receptor já consumia esse
  byte corretamente. O patch acrescenta o avanço que faltava.
* Código em regiões sem chamadas externas das antigas rotinas BIOS `InitPAD`,
  não usadas pelo `InitTAP`: `80093b00..80093df4` e `80093e54..80094034`.
  A progressão cooperativa usa também `80093df4..80093e34`, antes ocupado pelos
  quatro stubs BIOS do InitPAD inativo. Os stubs usados por InitTAP em
  `80093e34`/`80093e44` e as rotinas de memory
  card a partir de `80094034` foram preservados. O build valida os bytes de
  origem, os hooks, os limites de cada região e a ausência de BSS novo.
* O driver de rede é preservado, com a etiqueta de matchmaking `duke-ds = 4`
  já usada nesta variante. O formato de pacote já previa o byte de mira vertical.
* `build.json` contém os hashes, endereços e tamanhos do resultado.

## Validação e ferramentas

`verification.json` registra testes do código MIPS executando numa partida:
zona morta, inclinação parcial/total, deslocamento, giro, mira vertical,
movimento e mira simultâneos, tiro, pulo, agachamento e uso. Além dos comandos,
o teste confere posição, ângulo e horizonte reais do jogador.
`verification-buttons.json` conserva o registro histórico da primeira versão.
Para o perfil MODERN/Vita e o regulador desta atualização, consulte o relatório abaixo.

`verification-tuning.json` registra os dez níveis de giro, pitch fracionário
com inclinação parcial no nível 1, todos os botões do perfil Vita, tiro/chute
simultâneos e os retornos ao NUKEM2 digital e DOOMED analógico. O teste de chute
confere também o timer real de animação/ação do jogador.
`verification-menu-speed.json` registra a passagem do menu por 10 e a volta a 1.
`verification-layout-diff.json` é o registro histórico da troca de perfis:
somente a região do mapeador mudou entre v2 e v3.
`verification-coop-diff.json` registra a correção posterior do cooperativo,
limitada ao bloco de início de partida.

`verification-network.json`: após três transições cooperativas até Toxic Dump,
MODERN/Vita em 3/10 e NUKEM2 em 7/10 foram exercitados nas duas instâncias.
Cada jogador andou e girou
enquanto movia a mira vertical; o perfil Vita também atirou e chutou juntos.
O timer de chute ficou ativo nas duas instâncias. Após a
desaceleração, as duas instâncias tinham **posição, ângulo e horizonte
idênticos para cada jogador no mesmo tic da simulação**. A substituição dos relatórios foi desligada ao
terminar. A comparação inicial descobriu o erro do encoder descrito acima;
o resultado salvo corresponde à versão corrigida.

`start_emulator.ps1` cria uma instância isolada com API local em 8191;
use `start_emulator.ps1 -BootCD` para testar o boot da imagem sem injeção de EXE.
`start_network.ps1` cria duas em 8192/8193 e seus bridges HDLC locais.
`stop_emulators.ps1` encerra somente os processos desses perfis de teste.
Os perfis, cartões, logs e PIDs ficam nas respectivas pastas desta pasta.
`verify_live.py` requer uma partida já iniciada em Hollywood Holocaust.
`verify_network.py` requer uma partida multiplayer já iniciada nas duas instâncias.
`verification-coop-progression.json` registra Hollywood → Red Light → Death Row;
`verification-coop-third-transition.json` registra a continuação até Toxic Dump.
`verification-progression-release.json` confere os dois executáveis e a leitura
de cada um de volta das imagens de CD atualizadas.
`verify_progression.py` requer o menu de multiplayer conectado em DUKEMATCH SPAWN.
`verify_coop.py` registra as configurações e inimigos do cooperativo após armar
`duke_enemies?arm` nos dois emuladores, antes de iniciar a fase.
`test_multiplayer_mode.py 0` e `test_multiplayer_mode.py 2` verificam os dois
modos Dukematch; requerem o menu multiplayer conectado, em DUKEMATCH SPAWN.

O Lua `probe.lua` oferece relatórios sintéticos **somente para teste**, antes
do decoder nativo. `duke_axes?off` desativa a substituição. A execução normal
do EXE e do CD não depende de Lua, de API ou de PCSX-Redux.

O inicializador `pcsx-redux.exe` abre um processo `pcsx-redux.main` separado.
O fixture de rede encerra o filho antes de reiniciar, para liberar as portas.
Se uma porta ainda estiver ocupada durante um reinício, a tela Configuration →
Network do emulador mostra o erro; depois de a porta ser liberada, use Restart
nos serviços Web Server/SIO1. Isso é uma limitação do fixture de teste.

Ainda é necessário testar o controle físico e o CD em um PS1 real. A sensação
da mira pode precisar de ajuste com o DualShock em mãos.
