param([string]$Key="$env:USERPROFILE/.ssh/nextgen_lab_ed25519",[int]$Port=8765,[switch]$EnableRuns,[string]$Python="")
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
if(-not $Python){
    $ProjectPython=Join-Path (Split-Path -Parent $PSScriptRoot) '.venv/Scripts/python.exe'
    if(Test-Path -LiteralPath $ProjectPython){$Python=$ProjectPython}else{$Python='python'}
}
$DashboardArguments=@('-m','lab.dashboard','--key',$Key,'--port',"$Port")
if($EnableRuns){$DashboardArguments+='--enable-runs'}
& $Python @DashboardArguments
if($LASTEXITCODE -ne 0){throw 'Dashboard exited with an error'}
