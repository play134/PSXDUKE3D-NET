# Duke Nukem: Total Meltdown (SLUS-00355): patch do link

## Controle moderno com DualShock

O protótipo `duke_net_dualshock.exe` combina este multiplayer com movimento na
alavanca esquerda e mira horizontal/vertical na direita. A imagem separada fica
em `cd_dualshock/d.cue`. Instruções, botões, compilação e validação:
[analog/README.md](analog/README.md). As variantes `duke_net.exe` / `cd_patched`
e DualShock / `cd_dualshock` incluem a correção dos monstros no cooperativo.
Também incluem a [continuidade entre fases](COOP-PROGRESSION.md): o cooperativo
mantém o link e segue a sequência da campanha. Validação: Hollywood → Red Light
District → Death Row → Toxic Dump, com dois jogadores.

Atualização de 03/12/2026: **TURN SPEED regula a mira de 1 a 10**, com padrão
3/10. **MODERN em modo analógico** usa o perfil inspirado no Vita (R1 atira,
L1 dá chute rápido). **NUKEM2** recebeu o antigo perfil MODERN (R2 atira).
`duke_net_dualshock_v2.exe` preserva a disposição anterior dos perfis;
`duke_net_dualshock_v1.exe` preserva a primeira versão do controle.

A correção e a investigação sobre os inimigos no cooperativo estão em
[COOP-MONSTERS.md](COOP-MONSTERS.md). O cooperativo agora inicia com monstros;
as regras de monstros do Dukematch foram mantidas. Os executáveis anteriores
ficaram em `duke_net_pre_coop_monsters.exe` e `duke_net_dualshock_v3.exe`.

Este é o objetivo: um link cable que funcione num emulador e por um bridge serial↔UDP, como base para o netcode tolerante a latência já feito para o PSX Doom (`Z:\Claude\PSXDOOM-RE`).

## Como o link original funciona

* Usa a `libcomb` do Psy-Q. Os pacotes passam por `read`/`write` no dispositivo `sio:`, e `_comb_control` fica em `8009ec2c`.
* A recepção é assíncrona, um byte por vez. O callback em `80063c84` grava cada byte no buffer circular de 2 KB do jogo (`800b62e0`, escrita em `800cd160`, leitura em `800cced0`) e pede o próximo.
* O envio passa por um wrapper de `write` (`8006278c`). A `libcomb` espera o CTS a cada byte e liga e desliga o RTS como controle de fluxo.
* Detecção do cabo: `(STAT & 0x180) == 0x180`, isto é, DSR e CTS ligados, significa "sem cabo". Fica em `8002e0bc` (menu) e `8002c73c`.
* Handshake (`80062808`):
  1. espera o CTS (`80062880`, "waiting for other player");
  2. troca valores de 4 bytes vindos do `VSync(-1)`;
  3. devolve o valor recebido como eco e confere;
  4. o menor valor define quem é o jogador 1.
* O protocolo de pacotes tem sequência e confirmação de 3 bits, checksum CRC16 (`80062d34`) e um buffer de envio de 16 KB por jogador.
* Os timeouts são curtos: a leitura desiste em 20 ticks (`80063df0`).

## Por que não funcionava no PCSX-Redux

* **Modo Raw:** DSR e CTS ficam sempre em 1, então o jogo conclui "sem cabo".
* **Modo Protobuf:** o emulador só transmite o estado das linhas quando o jogo escreve no registrador de controle, e só aceita bytes recebidos com o RTS do receptor ligado. Como a `libcomb` alterna o RTS a cada byte, bytes se perdem. Além disso, passa só uns 50–100 bytes/s.

## O patch (`patch/`)

* `duke_link.c` é um driver SIO1 por interrupção, ligado em `8009e634`, por cima da `libcomb`/`libsio`, que ficam sem uso. A região vai até `8009f9e4`; o patch atual ocupa até `8009f86c`.
  * O ISR grava os bytes recebidos direto no buffer do jogo. Até o jogo pedir a primeira leitura depois de iniciar o link, eles ficam num buffer próprio de 512 bytes, porque o jogo zera o buffer dele logo depois do `AddCOMB`.
  * O envio passa por um buffer de 1 KB drenado pela IRQ de TX.
  * **A presença vai dentro do fluxo de bytes, sem RTS/CTS.** Os bytes `0x7D`/`0x7E` do jogo são escapados (`0x7D`, `b^0x20`), e `0x7E 0x01` / `0x7E 0x00` querem dizer "entrei" / "saí do multiplayer". `_comb_control(3,1)`, que é o laço "waiting for other player", devolve esse estado. Enquanto o jogo espera, o anúncio se repete cerca de 4 vezes por segundo. As linhas físicas ficam sempre ligadas. Isso funciona no modo Raw do emulador, por um bridge UDP e com cabo de 3 fios.
  * **O MULTIPLAYER acende só com o outro lado presente.** No menu principal, o driver manda um anúncio (`0x7E <estado>`) a cada ~20 quadros. A checagem de cabo do jogo (`_comb_control(0,0)`) informa "linhas ativas" só se chegou algum byte do outro lado nos últimos 120 vblanks (~2 s); senão devolve `0x180`, o "sem cabo" original. O item fica cinza sem cabo, com o bridge parado ou com o outro console desligado, e acende em menos de 1 s quando o caminho inteiro funciona. Serve de diagnóstico da fiação. Testado nas duas direções no PCSX-Redux: derrubando o bridge, o item apaga em menos de 4 s; religando, acende e a conexão vai até a partida.
  * Os buffers são zerados ao entrar e ao sair do multiplayer. Antes, bytes da sessão anterior vazavam para o handshake seguinte.
  * As 7 chamadas de `ResetCallback` passam por um wrapper que registra a IRQ8 de novo. `write`, `read` e `_comb_control` também conferem o handler.
* `build_patch.py` confere as 39 chamadas originais e as redireciona. Também aumenta o timeout de leitura de 20 para 300 ticks.

```powershell
cd Z:\Claude\DUKE-NET\patch
$env:PSYQ_PATH = "C:\psyq\bin"; $env:PATH = "C:\psyq\bin;$env:PATH"
ccpsx -O2 -G0 -c -o duke_link.obj duke_link.c
psylink /p /m /c /q '@duke.lnk,duke.bin,duke.sym,duke.map'
python build_patch.py ..\orig.exe ..\duke_net.exe
```

Para testar sem gravar o CD: `pcsx-redux -iso <cue original> -exe Z:\Claude\DUKE-NET\duke_net.exe -run`. As duas instâncias rodam como servidor SIO1 em modo Raw (portas 6699 e 6700), cada uma com um `netbridge.py --raw --tcp-connect` e UDP entre os bridges.

## Estado atual (01/12/2026)

* **Funciona:** duas instâncias do PCSX-Redux conectam, o mestre escolhe a fase e os dois entram juntos num Dukematch (Quirk of Fate). Em jogo, cada lado manda cerca de 2,3 KB/s, com 0 bytes descartados e `numplayers = 2` estável.
* **Bugs achados no caminho:**
  * O modo Protobuf do emulador zera o FIFO quando há mais de 8 bytes pendentes. Por isso o teste usa o modo Raw, e a presença foi para dentro do fluxo.
  * Pacotes antigos da sessão anterior entravam no handshake.
  * O jogo apaga a IRQ com `ResetCallback`.
  * Bytes do parceiro eram apagados pelo reset do buffer logo depois do `AddCOMB`.
* **Falta:**
  * Gravar o EXE na imagem do CD (setores Mode 2 com EDC/ECC).
  * Testes com latência e perda. O modo `--raw` do bridge não tolera perda de UDP; vai precisar de um modo com framing para o fluxo do Duke.
  * Teste em hardware.
  * Ver se o próprio protocolo do Duke (janela de 3 bits, timeouts) segura latência de internet.

## Camada confiável (versão atual do driver)

O protocolo do Duke supõe um fluxo de bytes sem perda; a `libcomb` garantia isso com controle de fluxo byte a byte. No PS1 real a partida caía em segundos, provavelmente porque o FIFO de 8 bytes da porta transborda durante a leitura de CD e o vídeo. Agora o driver mantém essa garantia sobre caminhos com perda:

* **Quadros:** `7E tipo corpo CRC16 7E`, com `7E`/`7D` escapados.
  * `D seq dados`: cada `write` do jogo vira um ou mais quadros de até 128 bytes. Go-back-N com janela de 15 quadros, reenvio depois de 20 vblanks sem progresso, e reenvio rápido após duas confirmações repetidas.
  * `A esperado`: confirmação. `P estado`: presença, que acende o MULTIPLAYER.
* **Recepção sem buffer extra:** o corpo é escrito direto no buffer do jogo, e o índice de escrita só avança com CRC e sequência válidos.
* **Timer:** a chamada `VSyncCallback` do jogo (`800834f0`) foi envolvida. Reenvio e anúncios de presença rodam a cada vblank, mesmo com o jogo parado esperando dados.
* **Som:** o callback de VSync do jogo (`80085b5c`) é o que roda o motor de efeitos sonoros. O wrapper de `ResetCallback` apagava esse callback a cada chamada, e os efeitos ficavam mudos (a música, que é faixa de CD, continuava). Na `libetc`, `ResetCallback` não faz nada depois da primeira vez (flag em `800af9b0`); agora o wrapper só esquece o callback quando a `libetc` realmente reinicia.
* **Espaço:** tudo ocupa até `8009f9bc`, de um limite de `8009f9e4`. Para caber, o estado do driver ficou numa única struct e o buffer de envio tem 512 bytes.
* **Bridge:** `netbridge.py --hdlc` (implica `--raw`) manda **um quadro por datagrama**. Assim, um datagrama perdido custa um quadro, que é reenviado. Use `--hdlc` nas duas pontas com o Duke.

**Cooperativo e saída da partida (03/12/2026):**
* O menu GAME TYPE do jogo pulava o modo 1, COOPERATIVE PLAY: somava 2 a cada troca (0 → 2 → 0). O texto e o código de spawn do modo (`800323cc`) continuam no jogo. O patch troca o `addiu v0,v0,2` de `8002cffc` por `+1`, e o ciclo fica Dukematch Spawn → Cooperative Play → Dukematch No Spawn. Testado entre dois PCSX-Redux: uma partida cooperativa em Hollywood Holocaust começou nos dois, com o outro jogador visível.
* Com o timeout de leitura em 300 vblanks (5 s por leitura), um console cuja partida o outro abandonou ficava minutos no placar, desistindo de uma leitura por vez. O laço de leitura (`80063e54`) agora compara o limite com `dk_tick`, atualizado pelo driver a cada vblank: é o contador do jogo (`800b46d0`), adiantado em 2²⁰ enquanto o outro lado está fora do multiplayer (quadro de presença `P 0`, enviado no `DelCOMB`). A leitura desiste na hora, e o limite de 5 s continua valendo para atrasos de rede. Testado: com "Quit to main menu" num emulador, o outro voltou ao menu principal junto, em menos de 20 s.
* As versões anteriores ficaram em `duke_net_prev.exe`, `duke_net_dualshock_prev.exe` e `patch/duke_link_pre_tick.c`.

**Redundância no bridge (`--redundancy N`, 03/12/2026):** cada datagrama leva também os N quadros anteriores, e o bridge que recebe entrega cada quadro uma vez, em ordem. Um datagrama perdido é recuperado pelo seguinte, um quadro do jogo depois (~33 ms), em vez de esperar a confirmação repetida ou o RTO de 20 vblanks (333 ms) do driver. Isso não muda o PS1 nem o servidor. Com `--server`, a fila fica `<jogo>.r/hdlc/1`, então só pareia com outro bridge que também use redundância; as duas pontas precisam do mesmo ajuste. O tráfego por bridge vai de ~2,3 KB/s para ~7 KB/s com N = 2, ainda bem abaixo do limite do servidor (32 KB/s). Num teste com 10% de perda simulada, sem o jogo, chegaram 272 de 300 quadros sem redundância e 299 de 300 com `--redundancy 2`, direto e pelo `matchserver.py`. O log do bridge mostra `redundancy: recovered X, lost Y`: X são datagramas perdidos que a redundância cobriu, Y os que nem ela cobriu.

**Teste entre dois PCSX-Redux** com `--hdlc --sim-loss 5 --sim-delay 30 --sim-jitter 20` nas duas pontas: os dois conectaram, entraram em Hollywood Holocaust e jogaram ~45 s. Os bridges descartaram ~1.140 datagramas, o driver fez ~520 reenvios, e não houve nenhuma escrita abandonada nem queda.

**Ressalvas:**
* Com essa perda, o menu do mestre perde teclas às vezes, porque o `write` bloqueia enquanto a janela de envio está cheia.
* O simulador do bridge antes reordenava pacotes com o jitter. Agora preserva a ordem, que é o comportamento normal de uma rede.

A versão anterior do driver, sem camada confiável, ficou em `patch/duke_link_v1.c` e `duke_net_v1.exe`.

## Imagens de CD com patch

| Jogo | Imagem | Como foi gerada |
| --- | --- | --- |
| Duke Nukem: Total Meltdown | `Z:\Claude\DUKE-NET\cd_patched\Duke Nukem - Total Meltdown (USA).cue` | `tools/inject_exe.py`: grava o `SLUS_003.55` com patch nos mesmos setores (16 mudaram), com EDC/ECC recalculado. Antes de gravar, o script confere o cálculo contra os 329 setores originais. |
| PSX Doom | `Z:\Claude\PSXDOOM-RE\PSXDOOM\GAME\PSXDOOM.cue` | `tools/build_all.ps1` (Psy-Q + mkpsxiso) |

```powershell
python Z:\Claude\DUKE-NET	ools\inject_exe.py "<cue original>" Z:\Claude\DUKE-NET\cd_patched SLUS_003.55 Z:\Claude\DUKE-NET\duke_net.exe
```

As duas foram bootadas pelo BIOS no PCSX-Redux (sem `-exe`) e chegaram a uma partida em rede entre duas instâncias.

**No PS1 real:** grave o `.cue/.bin` num CD-R para um console com modchip ou Tonyhax, ou carregue só o EXE pelo Unirom/`nops`. Os dois consoles, ou o console e o emulador, precisam rodar a versão com patch. Fiação e baud do bridge estão em `PSXDOOM-RE/NETCODE.md`.

## Ferramentas (`tools/`)

* `mipsdis.py`: disassembler R3000 com busca de referências, strings e acessos ao SIO.
* `poke.py`: lê e escreve na RAM do PCSX-Redux pela API web (`WebServer` ligado).
* `dkstat.py`: contadores do driver (`dk_stats`) e estado do link nos dois emuladores.
* `tcpdelay.py`: proxy TCP com latência e trace decodificado do SIO1 no modo Protobuf (`--trace`).
* `dkwatch.py`: amostragem periódica do `dkstat`.
* `inject_exe.py`: substitui um arquivo do mesmo tamanho numa imagem MODE2/2352, com EDC/ECC.

Ajustes feitos só na RAM, para testes no emulador (não fazem parte do patch):
* `80020e5c ← 1000ffca`: menu sem timeout para a demo.
* `800628bc ← 1000fff0`: o laço de espera não cancela com botão apertado. No jogo original, segurar o botão da seleção cancela a conexão; o toque de teclado da automação dura demais.
