# PSXDUKE3D-NET — Duke Nukem: Total Meltdown online

Patch para o **Duke Nukem: Total Meltdown** de PlayStation (USA, SLUS-00355) que faz o modo link cable funcionar **em emulador e pela internet**, com Dukematch e **Cooperativo**, além de um perfil de **controle moderno com DualShock** (duas alavancas e mira vertical).

Não existe código-fonte do jogo: o patch é escrito em C (Psy-Q) e injetado no executável original. Você aplica no **seu próprio** `SLUS_003.55`; nenhum arquivo do jogo é distribuído aqui.

## O que o patch faz

**Link (`patch/`)**
- Troca a `libcomb`/`libsio` do jogo por um **driver SIO1 por interrupção** (`duke_link.c`), escrito na mesma região de memória.
- **Camada confiável**: quadros `7E tipo corpo CRC16 7E`, Go-back-N com janela de 15 quadros e reenvio automático. O protocolo do Duke supõe um fluxo sem perda, e agora tem isso mesmo sobre UDP.
- **Presença dentro do fluxo de bytes**, sem depender das linhas RTS/CTS: funciona no modo Raw do emulador, pelo netbridge e com cabo de 3 fios. O item MULTIPLAYER só acende quando o outro console está de fato do outro lado, o que serve de diagnóstico da ligação.
- Timeout de leitura maior (20 → 300 ticks) e saída imediata quando o outro jogador sai da partida.
- Corrige o som dos efeitos, que o `ResetCallback` silenciava.

**Cooperativo**
- Libera o modo **COOPERATIVE PLAY**, que existia no jogo mas era pulado pelo menu.
- Inicia o cooperativo **com monstros** ([COOP-MONSTERS.md](COOP-MONSTERS.md)).
- **Continuidade entre fases**: o link se mantém e a partida segue a campanha ([COOP-PROGRESSION.md](COOP-PROGRESSION.md)).

**Controle moderno (`analog/`)**
- Alavanca esquerda anda, direita vira e mira para cima/baixo.
- Perfis **MODERN** (inspirado no Vita: R1 atira, L1 chuta) e **NUKEM2** (R2 atira).
- **TURN SPEED de 1 a 10** no menu de opções.
- Detalhes e tabela de botões: [analog/README.md](analog/README.md).

## Download

Baixe o patcher em **[Releases](https://github.com/play134/PSXDUKE3D-NET/releases)** e arraste o `.cue` do seu CD (USA, SLUS-00355) para cima do `PSXDUKE3D-NET-patcher.exe`. Ele confere o CD, pergunta a versão (controle original ou DualShock) e cria uma cópia com patch ao lado do original. O pacote contém só as diferenças do patch, nenhum arquivo do jogo.

## Compilar e aplicar

Requisitos: Psy-Q SDK em `C:\psyq`, Python 3 e o CD original (bin/cue).

1. Copie o `SLUS_003.55` do seu CD para a raiz do repositório como `orig.exe` (com o `dumpsxiso` do [mkpsxiso](https://github.com/Lameguy64/mkpsxiso), por exemplo).
2. Compile o driver e aplique o patch do link:
   ```powershell
   cd patch
   $env:PSYQ_PATH = "C:\psyq\bin"; $env:PATH = "C:\psyq\bin;$env:PATH"
   ccpsx -O2 -G0 -c -o duke_link.obj duke_link.c
   psylink /p /m /c /q '@duke.lnk,duke.bin,duke.sym,duke.map'
   python build_patch.py ..\orig.exe ..\duke_net.exe
   ```
3. (Opcional) Controle DualShock, que gera `duke_net_dualshock.exe`:
   ```powershell
   cd ..\analog
   .\build.ps1
   ```
4. Grave o executável numa cópia do seu CD. O script recalcula o EDC/ECC dos setores alterados:
   ```powershell
   python tools\inject_exe.py "C:\caminho\Duke Nukem - Total Meltdown (USA).cue" cd_patched SLUS_003.55 duke_net.exe
   ```

O resultado em `cd_patched\` roda no emulador ou num PS1 com modchip, Tonyhax ou Unirom. Os dois consoles precisam da versão com patch.

## Jogar online

Cada console fala serial com um PC rodando o **netbridge** (o mesmo do [PSX Doom netplay](https://github.com/play134/PSXDOOM-RE/tree/netplay)), que leva os quadros do link por UDP/TCP:

```
PS1 A ──serial── netbridge A ══ internet ══ netbridge B ──serial── PS1 B
```

Pelo servidor de pareamento (ninguém abre porta, e o bridge reconhece o Duke sozinho):

```powershell
pip install pyserial
python netbridge.py --serial COM3 --baud 117647 --server SERVIDOR:51134
```

- **Console real**: adaptador USB-serial de **3,3 V**, PS1 TX→RX, RX→TX e GND.
- **Emulador** ([PCSX-Redux](https://github.com/grumpycoders/pcsx-redux)): SIO1 como servidor TCP em modo Raw, e `--tcp-connect 127.0.0.1:PORTA` no lugar de `--serial`.
- O bridge usa redundância (`--redundancy 2`) por padrão com o Duke: um datagrama perdido é recuperado pelo seguinte, sem esperar o reenvio do driver.

O netbridge e o servidor de pareamento ficam num repositório próprio.

## Estado

- Duas instâncias do PCSX-Redux conectam e jogam Dukematch e Cooperativo.
- Dukematch com 30 ms ±20 ms de atraso e 5% de perda simulados: cerca de 1.100 datagramas descartados em 45 s, sem nenhuma queda.
- Cooperativo validado com dois jogadores de Hollywood Holocaust a Toxic Dump, passando pelas trocas de fase.
- A imagem com patch dá boot pelo BIOS no emulador e chega à partida em rede.
- Limitação conhecida: com muita perda, o menu do jogador mestre às vezes perde um toque de botão.

O histórico completo da investigação (endereços, bugs encontrados, testes) está em [DEVLOG.md](DEVLOG.md).

## Arquivos

| Pasta | Conteúdo |
| --- | --- |
| `patch/` | Driver do link (`duke_link.c`), aplicação do patch e correções do cooperativo |
| `analog/` | Controle DualShock (`modern.c`, `axis.c`) e build |
| `release/` | `make_release.py` gera o patcher (`dist/PSXDUKE3D-NET-patcher.py`) a partir dos EXEs compilados |
| `tools/` | `inject_exe.py`: grava o EXE com patch numa cópia do CD, com EDC/ECC |

## Créditos

- **play134**: engenharia reversa, patch do link, cooperativo e controle moderno. YouTube: [@play134](https://www.youtube.com/@play134).
- **lameguy64**: [mkpsxiso](https://github.com/Lameguy64/mkpsxiso).
- **grumpycoders**: [PCSX-Redux](https://github.com/grumpycoders/pcsx-redux), usado em todos os testes.

Duke Nukem é marca da Gearbox Software. Este projeto não contém nem distribui arquivos do jogo.
