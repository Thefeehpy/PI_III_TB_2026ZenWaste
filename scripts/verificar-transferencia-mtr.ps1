[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$RaizPrivada,
    [Parameter(Mandatory)][string]$BinPostgreSQL
)

$ErrorActionPreference = 'Stop'
$raiz = (Resolve-Path -LiteralPath $RaizPrivada).Path
$bin = (Resolve-Path -LiteralPath $BinPostgreSQL).Path
$dados = Join-Path $raiz 'pgdata'
if (-not (Test-Path -LiteralPath (Join-Path $dados 'global/pg_control') -PathType Leaf)) {
    throw 'Controle do PostgreSQL isolado ausente.'
}
if (Test-Path -LiteralPath (Join-Path $dados 'postmaster.pid')) {
    throw 'Verifique a cópia física com o cluster isolado encerrado.'
}

$controle = Join-Path $bin 'pg_controldata.exe'
$localidade = $env:LC_ALL
try {
    $env:LC_ALL = 'C'
    $linhas = & $controle $dados
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao ler o controle PostgreSQL.' }
} finally {
    $env:LC_ALL = $localidade
}
if (-not ($linhas -match '^Database cluster state:\s+shut down\s*$')) {
    throw 'O checkpoint do PostgreSQL precisa indicar encerramento normal.'
}
$linhaIdentidade = $linhas | Select-String '^Database system identifier:\s+(\d+)\s*$'
$config = Get-Content -LiteralPath (Join-Path $raiz 'configuracao-isolada.json') -Raw | ConvertFrom-Json
$esperado = $config.MTR_ISOLADO_ESPERADO
if (-not $linhaIdentidade -or $esperado.perfil -ne 'MTR_ISOLADO' -or $esperado.host -ne '127.0.0.1' -or
    $linhaIdentidade.Matches[0].Groups[1].Value -ne [string]$esperado.system_id) {
    throw 'Identidade do PostgreSQL isolado divergente.'
}

foreach ($nome in @('cadastro-api10.json', 'resultado-hml-perfil-ensaio-20261202.json',
                   'diagnostico-api14-ensaio04.json', 'reconciliacao-api14-close01.json',
                   'postgres-local.pw', 'chave-api10-hml-02-exec.b64')) {
    if (-not (Test-Path -LiteralPath (Join-Path $raiz $nome) -PathType Leaf)) {
        throw "Evidência esperada ausente: $nome"
    }
}
$pasta = Join-Path $raiz 'mtr-hom-03-documentos'
$pdfs = @(Get-ChildItem -LiteralPath $pasta -Filter '*.pdf' -File)
if ($pdfs.Count -eq 0) { throw 'Nenhum PDF privado encontrado.' }
foreach ($pdf in $pdfs) {
    $esperadoPdf = [regex]::Match($pdf.BaseName, '-([a-f0-9]{64})$')
    if (-not $esperadoPdf.Success -or
        (Get-FileHash -LiteralPath $pdf.FullName -Algorithm SHA256).Hash -ne $esperadoPdf.Groups[1].Value) {
        throw 'Um PDF privado diverge do SHA-256 registrado no nome.'
    }
}
[pscustomobject]@{ ClusterIsoladoConferido = $true; PDFsConferidos = $pdfs.Count }
