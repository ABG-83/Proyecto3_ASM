param([switch]$SinRepetirAnalisis)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$buildRoot = (Resolve-Path (Join-Path $projectRoot '../build')).Path
$pythonTool = Join-Path $buildRoot 'venv/Scripts/python.exe'
$tectonicTool = Join-Path $buildRoot 'tectonic/tectonic.exe'
$outputFolder = Join-Path $projectRoot 'datos/modelado_v36/cierre_v36'
$paperBuild = Join-Path $buildRoot 'paper_cierre'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:ZIG_GLOBAL_CACHE_DIR = Join-Path $buildRoot 'zig-global'
$env:ZIG_LOCAL_CACHE_DIR = Join-Path $buildRoot 'zig-local'

function Invoke-Checked {
    param([string]$Tool, [string[]]$Arguments)
    & $Tool @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Fallo ($LASTEXITCODE): $Tool $Arguments" }
}
function Invoke-Analysis {
    Invoke-Checked $pythonTool @('scripts/python/comparar_modelos.py','--cierre')
    Invoke-Checked $pythonTool @('scripts/python/simular_controladores_v36.py')
    Invoke-Checked $pythonTool @('scripts/python/generar_paper_v36.py')
}
function Get-ArtifactHashes {
    $hashes = [ordered]@{}
    $folders = @($outputFolder, (Join-Path $projectRoot 'documentacion/paper/generados'))
    foreach ($folder in $folders) {
        foreach ($file in (Get-ChildItem -LiteralPath $folder -Recurse -File | Sort-Object FullName)) {
            $hashes[$file.FullName] = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
        }
    }
    foreach ($name in @('evidencia_v36.png','control_exploratorio_v36.png')) {
        $file = Join-Path $projectRoot "documentacion/paper/figuras/$name"
        $hashes[$file] = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
    }
    return $hashes
}

Push-Location $projectRoot
try {
    $branch = (git branch --show-current).Trim()
    if ($branch -ne 'fix/v36-seguridad-validacion') { throw "Rama no autorizada: $branch" }
    if (!(Test-Path -LiteralPath $pythonTool) -or !(Test-Path -LiteralPath $tectonicTool)) {
        throw 'Faltan Python local o Tectonic: consultar CIERRE_PROYECTO3_ASM.md.'
    }
    Invoke-Analysis
    $hashesBefore = Get-ArtifactHashes
    $reproducible = $null
    if (!$SinRepetirAnalisis) {
        Invoke-Analysis
        $hashesAfter = Get-ArtifactHashes
        $reproducible = (ConvertTo-Json $hashesBefore -Compress) -ceq (ConvertTo-Json $hashesAfter -Compress)
        if (!$reproducible) { throw 'Los artefactos numericos/graficos difieren en la reejecucion.' }
    }
    Invoke-Checked $pythonTool @('-m','pytest','tests','-q','-p','no:cacheprovider',
        "--basetemp=$buildRoot/pytest_cierre","--junitxml=$buildRoot/cierre-tests.xml")
    foreach ($name in @('nucleo','seguridad','logger','reset_sensor')) {
        $executable = Join-Path $buildRoot "verificar_${name}_cierre.exe"
        Invoke-Checked $pythonTool @('-m','ziglang','c++','-std=c++17','-Wall','-Wextra',
            '-Itests/stubs','-Ifirmware/BancoFrenado',"tests/verificar_$name.cpp",'-o',$executable)
        '' | & $executable
        if ($LASTEXITCODE -ne 0) { throw "Fallo arnes $name" }
    }
    Invoke-Checked 'platformio' @('run','--project-dir','tests/esp32s3')
    New-Item -ItemType Directory -Force $paperBuild | Out-Null
    # A fresh PDF is required; never verify a stale PDF from an earlier run.
    if (Test-Path -LiteralPath "$paperBuild/main.pdf") { Remove-Item -LiteralPath "$paperBuild/main.pdf" }
    Invoke-Checked $tectonicTool @('--keep-logs','--keep-intermediates','--outdir',$paperBuild,'documentacion/paper/main.tex')
    if (!(Test-Path -LiteralPath "$paperBuild/main.pdf")) { throw 'LaTeX no genero un PDF nuevo.' }
    Invoke-Checked $pythonTool @('scripts/python/verificar_paper_v36.py',"$paperBuild/main.pdf",'--render',"$paperBuild/render")
    $latexLog = Get-Content -LiteralPath "$paperBuild/main.log" -Raw
    if ($latexLog -match 'Overfull|Missing character|undefined references|Citation.+undefined') {
        throw 'El log LaTeX contiene defectos pendientes.'
    }
    Copy-Item -LiteralPath "$paperBuild/main.pdf" -Destination 'documentacion/paper/Proyecto3_ASM_cierre.pdf' -Force
    $manifest = Get-Content -LiteralPath "$outputFolder/manifest_originales.json" -Raw | ConvertFrom-Json
    foreach ($entry in $manifest.PSObject.Properties) {
        $actual = (Get-FileHash -LiteralPath (Join-Path $projectRoot $entry.Name) -Algorithm SHA256).Hash
        if ($actual.ToLowerInvariant() -ne $entry.Value) { throw "Original alterado: $($entry.Name)" }
    }
    [xml]$junit = Get-Content -LiteralPath "$buildRoot/cierre-tests.xml" -Raw
    $suite = $junit.testsuites.testsuite
    if ([int]$suite.failures -ne 0 -or [int]$suite.errors -ne 0 -or [int]$suite.skipped -ne 0) {
        throw 'JUnit reporta fallos, errores o saltos.'
    }
    $report = [ordered]@{
        rama=$branch; pruebas_python=[int]$suite.tests; errores=0; fallos=0; saltos=0;
        arneses_cpp=@('nucleo','seguridad','logger','reset_sensor'); firmware_compilado=$true;
        carga_firmware=$false; pid_fisico_habilitado=$false; puertos_fisicos_abiertos=$false;
        originales_intactos=$true; originales_comprobados=@($manifest.PSObject.Properties).Count;
        artefactos_reproducidos=$hashesBefore.Count; reproduccion_sha256_identica=$reproducible;
        pdf_verificado='4 paginas maximo; renderizadas; revisar visualmente tras cambios';
        pdf_sha256=(Get-FileHash -LiteralPath 'documentacion/paper/Proyecto3_ASM_cierre.pdf' -Algorithm SHA256).Hash;
        validacion_fisica_pendiente=$true
    }
    $report | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath "$buildRoot/cierre_verificacion.json" -Encoding UTF8
    Write-Output 'CIERRE OFFLINE COMPLETADO. Sin autorizacion fisica de ganancias.'
} finally { Pop-Location }
