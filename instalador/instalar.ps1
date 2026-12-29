param([string]$Pacote, [string]$Destino = "$env:LOCALAPPDATA\Jarvis", [switch]$SoBase)
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$log = "$env:TEMP\instalar-jarvis.log"; try { Start-Transcript $log -Force | Out-Null } catch {}
function Passo($t) { Write-Host "`n> $t" -ForegroundColor Yellow }
function Caminho { $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User') + ";$env:USERPROFILE\.local\bin;$env:LOCALAPPDATA\Microsoft\WinGet\Links" }
function Programa($id, $nome, $fonte = 'winget') {
  Passo "Instalando $nome"
  winget install --id $id -e --source $fonte --accept-source-agreements --accept-package-agreements --disable-interactivity | Out-Host; Caminho
}
function AbreSeelen { Start-Process explorer.exe "shell:AppsFolder\$((Get-StartApps | ? { $_.Name -like 'Seelen*' } | Select-Object -First 1).AppID)" }  # pelo Explorer: abre como usuário comum mesmo se o instalador for administrador
function FechaSeelen {
  if (Get-Process seelen-ui -EA SilentlyContinue) { try { slu quit | Out-Null } catch {}; for ($i = 0; $i -lt 25 -and (Get-Process seelen-ui -EA SilentlyContinue); $i++) { Start-Sleep -Milliseconds 400 } }
  Get-Process seelen-ui -EA SilentlyContinue | Stop-Process -Force -Confirm:$false
}
function Roda($exe) { $ErrorActionPreference = 'Continue'; & $exe @args | Out-Host; if ($LASTEXITCODE) { throw "falhou (código $LASTEXITCODE): $exe $args" } }
try {
  Write-Host "`n  J A R V I S   -   instalador`n" -ForegroundColor Yellow
  if ([Environment]::OSVersion.Version.Build -lt 19041) { throw 'Precisa do Windows 10 (2004) ou mais novo.' }
  if (-not (Get-Command winget -EA SilentlyContinue)) { throw 'Não achei o winget. Instale o "Instalador de Aplicativo" pela Microsoft Store e rode de novo.' }
  if (([IO.DriveInfo]::new([IO.Path]::GetPathRoot($Destino))).AvailableFreeSpace -lt 8GB) { throw 'Precisa de pelo menos 8 GB livres no disco do Windows.' }
  if (-not $SoBase) {
    Write-Host "Vou instalar em $Destino : o Jarvis, o uv (Python), o Claude Code e o Seelen UI."
    Write-Host "Ele passa a iniciar com o Windows e a ouvir o microfone esperando 'Jarvis'."
    if ((Read-Host "Continuar? (s/n)") -notmatch '^[sSyY]') { return }
  }
  Caminho
  if (-not (Get-Command uv -EA SilentlyContinue)) { Programa 'astral-sh.uv' 'uv (cuida do Python)' }
  if (-not $SoBase) {
    if (-not (Get-Command claude -EA SilentlyContinue)) { Programa 'Anthropic.ClaudeCode' 'Claude Code (o cérebro)' }
    $wv = 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'HKCU:\SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
    if (-not ($wv | ? { (Get-ItemProperty $_ -EA SilentlyContinue).pv })) { Programa 'Microsoft.EdgeWebView2Runtime' 'WebView2 (desenha a ilha)' }
    if (-not (Get-AppxPackage Seelen.SeelenUI*)) { Programa 'Seelen.SeelenUI' 'Seelen UI (a ilha e a barra)' }
    if (-not (Get-AppxPackage Seelen.SeelenUI*)) { throw 'O Seelen UI não instalou. Abra a Microsoft Store, instale "Seelen UI" e rode este instalador de novo.' }
    Get-CimInstance Win32_Process -Filter "Name like 'python%'" | ? { $_.ExecutablePath -like "$Destino\*" } | % { Stop-Process -Id $_.ProcessId -Force -Confirm:$false }
  }

  Passo 'Copiando o Jarvis'
  New-Item -ItemType Directory -Force $Destino | Out-Null
  Expand-Archive -LiteralPath $Pacote -DestinationPath $Destino -Force   # a pasta data (memória e tarefas) não vem no pacote e fica como está

  Passo 'Preparando o Python (demora alguns minutos na primeira vez)'
  $py = "$Destino\.venv\Scripts\python.exe"
  if (-not (Test-Path $py)) { Roda uv venv --python 3.12 "$Destino\.venv" }
  Roda uv pip install -p $py -r "$Destino\instalador\requisitos.txt"
  $nv = @(Get-CimInstance Win32_VideoController | ? { $_.Name -match 'NVIDIA' }).Count -gt 0
  if ($nv -and -not $SoBase) { Passo 'Placa NVIDIA: instalando a aceleração'; Roda uv pip install -p $py -r "$Destino\instalador\requisitos-nvidia.txt" }

  Passo 'Baixando os modelos de voz'
  Roda $py -X utf8 "$Destino\instalador\configurar.py" base ([int]$nv)
  if ($SoBase) { Write-Host 'base pronta'; return }
  Roda $py -X utf8 "$Destino\instalador\configurar.py" skills

  Passo 'Login no Claude'
  Write-Host 'O Jarvis usa o seu plano do Claude. Se esta conta ainda não entrou aqui, vai abrir o navegador para você entrar.'
  & claude auth status | Out-Host
  if ($LASTEXITCODE) { & claude auth login | Out-Host }

  Passo 'Configurando o Seelen'
  $cfg = "$env:APPDATA\com.seelen.seelen-ui\settings.json"
  if (-not (Test-Path $cfg)) {  # primeira vez: deixa o Seelen criar a configuração dele antes
    AbreSeelen; for ($i = 0; $i -lt 90 -and -not (Test-Path $cfg); $i++) { Start-Sleep 1 }; Start-Sleep 8
  }
  FechaSeelen
  Roda $py -X utf8 "$Destino\instalador\configurar.py" seelen

  Passo 'Iniciar com o Windows'
  $w = New-Object -ComObject WScript.Shell
  Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Jarvis.lnk') -EA SilentlyContinue  # a esfera na tela já é o Jarvis
  foreach ($x in @(,@([Environment]::GetFolderPath('Startup'), '--dormindo'))) {
    $s = $w.CreateShortcut((Join-Path $x[0] 'Jarvis.lnk')); $s.TargetPath = "$Destino\.venv\Scripts\pythonw.exe"; $s.Arguments = ("jarvis.py " + $x[1]).Trim()
    $s.WorkingDirectory = $Destino; $s.IconLocation = "$Destino\app\jarvis.ico"; $s.Save()
  }
  Start-Process "$Destino\.venv\Scripts\pythonw.exe" -ArgumentList 'jarvis.py','--dormindo' -WorkingDirectory $Destino
  Start-Sleep 12; AbreSeelen
  Passo 'Conferindo a ilha'
  $log = "$Destino\data\jarvis.log"; $ok = $false
  for ($i = 0; $i -lt 60 -and -not $ok; $i++) { Start-Sleep 2; $ok = (Test-Path $log) -and (Select-String $log -Pattern '\[ilha\] conectada' -Quiet) }
  if ($ok) { Write-Host 'A ilha está ligada no Jarvis.' -ForegroundColor Green }
  elseif (-not (Get-Process seelen-ui -EA SilentlyContinue)) { Write-Host 'O Seelen não ficou aberto. Abra "Seelen UI" pelo menu Iniciar; se ele fechar sozinho, me mande o arquivo de log abaixo.' -ForegroundColor Red }
  else { Write-Host 'O Seelen abriu, mas a ilha ainda não conectou. Em Seelen > Widgets, ligue "Jarvis Ilha" e reinicie o PC.' -ForegroundColor Red }
  Write-Host "`nPronto. Diga 'Jarvis'. (Na primeira vez ele leva uns 20 segundos para acordar.)" -ForegroundColor Green
} catch {
  Write-Host "`nDeu erro: $_" -ForegroundColor Red
  Write-Host "Detalhes em $log. Pode rodar o instalador de novo que ele continua de onde parou."
  $script:falhou = 1
} finally { try { Stop-Transcript | Out-Null } catch {} }
if ($falhou) { exit 1 }
