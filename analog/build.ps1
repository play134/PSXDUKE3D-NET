param([ValidateRange(0,64)][int]$Deadzone=16,
      [ValidateRange(1,90)][int]$MoveSpeed=80,
      [ValidateRange(1,127)][int]$YawSpeed=80,
      [ValidateRange(1,32)][int]$PitchSpeed=8,
      [switch]$InvertY)
$ErrorActionPreference='Stop'
$env:PSYQ_PATH='C:\psyq\bin'
$env:PATH='C:\psyq\bin;'+$env:PATH
Push-Location $PSScriptRoot
try {
    $invert=[int]$InvertY.IsPresent
    ccpsx -O2 -G0 "-DMOVE_SPEED=$MoveSpeed" "-DYAW_SPEED=$YawSpeed" "-DPITCH_SPEED=$PitchSpeed" "-DINVERT_Y=$invert" -c -o modern.obj modern.c
    if ($LASTEXITCODE) { throw 'modern.c compilation failed' }
    ccpsx -O2 -G0 "-DDEADZONE=$Deadzone" -c -o axis.obj axis.c
    if ($LASTEXITCODE) { throw 'axis.c compilation failed' }
    psylink /p /m /c /q '@modern.lnk,modern.bin,modern.sym,modern.map'
    if ($LASTEXITCODE) { throw 'modern link failed' }
    psylink /p /m /c /q '@axis.lnk,axis.bin,axis.sym,axis.map'
    if ($LASTEXITCODE) { throw 'axis link failed' }
    python build.py
    if ($LASTEXITCODE) { throw 'EXE patch failed' }
    @{deadzone=$Deadzone;move=$MoveSpeed;yaw=$YawSpeed;pitch=$PitchSpeed;invert_y=$InvertY.IsPresent} |
        ConvertTo-Json | Set-Content -LiteralPath tuning.json
} finally { Pop-Location }
