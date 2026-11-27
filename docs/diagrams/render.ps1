<#
.SYNOPSIS
Valida i diagrammi PlantUML e genera SVG/PNG con la gerarchia di src.
#>
[CmdletBinding()]
param(
    [string]$PlantUmlJar,
    [ValidateSet('svg', 'png', 'all')]
    [string]$Format = 'all',
    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
$diagramRoot = $PSScriptRoot
$sourceRoot = Join-Path $diagramRoot 'src'

if (-not $PlantUmlJar) {
    $extensionRoot = Join-Path $env:USERPROFILE '.vscode\extensions'
    $bundledJars = @(Get-ChildItem -LiteralPath $extensionRoot -Directory -Filter 'jebbs.plantuml-*' -ErrorAction SilentlyContinue |
        ForEach-Object { Join-Path $_.FullName 'plantuml.jar' } |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf })
    $referenceJar = Join-Path $extensionRoot 'jebbs.plantuml-2.18.1\plantuml.jar'
    if (Test-Path -LiteralPath $referenceJar -PathType Leaf) {
        $PlantUmlJar = $referenceJar
    } elseif ($bundledJars.Count -gt 0) {
        $PlantUmlJar = $bundledJars | Sort-Object -Descending | Select-Object -First 1
    } else {
        throw 'JAR PlantUML non trovato. Passare -PlantUmlJar con il percorso di un JAR locale.'
    }
}

$PlantUmlJar = (Resolve-Path -LiteralPath $PlantUmlJar).Path
$javaCommand = (Get-Command java -ErrorAction Stop).Source
$sources = @(Get-ChildItem -LiteralPath $sourceRoot -Recurse -File -Filter '*.puml' | Sort-Object FullName)
if ($sources.Count -eq 0) {
    throw "Nessun diagramma trovato in $sourceRoot"
}

$versionInfo = @(& $javaCommand -jar $PlantUmlJar -version)
if ($LASTEXITCODE -ne 0) { throw 'Impossibile avviare PlantUML.' }
Write-Host $versionInfo[0]
if ($versionInfo[0] -notmatch 'PlantUML version 1\.2024\.3\b') {
    Write-Warning 'La raccolta di riferimento usa PlantUML 1.2024.3; verificare eventuali differenze di layout.'
}

$sourcePaths = @($sources | ForEach-Object { $_.FullName })
& $javaCommand '-Djava.awt.headless=true' -jar $PlantUmlJar -charset UTF-8 -failfast -checkonly @sourcePaths
if ($LASTEXITCODE -ne 0) { throw 'Controllo sintattico PlantUML fallito.' }
Write-Host "Sintassi verificata: $($sources.Count) diagrammi."
if ($CheckOnly) { return }

$formats = @($Format)
if ($Format -eq 'all') { $formats = @('svg', 'png') }
$groups = @($sources | Group-Object DirectoryName)
foreach ($outputFormat in $formats) {
    foreach ($group in $groups) {
        $relativeDirectory = $group.Name.Substring($sourceRoot.Length).TrimStart([char[]]'\/')
        $outputRoot = Join-Path $diagramRoot "rendered\$outputFormat"
        $outputDirectory = Join-Path $outputRoot $relativeDirectory
        New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null
        $groupPaths = @($group.Group | ForEach-Object { $_.FullName })
        & $javaCommand '-Djava.awt.headless=true' -jar $PlantUmlJar -charset UTF-8 -failfast2 "-t$outputFormat" -o $outputDirectory @groupPaths
        if ($LASTEXITCODE -ne 0) { throw "Rendering $outputFormat fallito: $relativeDirectory" }
    }
    Write-Host "Generati $($sources.Count) file $outputFormat in rendered/$outputFormat."
}
