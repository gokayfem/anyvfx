# First-use bootstrap for Windows 11 x64. Use -File to pass paths as separate arguments.
$ErrorActionPreference = 'Stop'
# PowerShell 7 hosts can pass a module path that omits Windows PowerShell's built-in modules.
$env:PSModulePath = [IO.Path]::Combine($PSHOME, 'Modules') + [IO.Path]::PathSeparator + $env:PSModulePath
if ($args.Count -lt 2) {
    throw 'Usage: powershell -File run.ps1 ABSOLUTE_PLUGIN_DATA_DIRECTORY setup|TOOL [args...]'
}
$data = $args[0]
$toolArgs = $args[1..($args.Count - 1)]
if ($data -notmatch '^(?:[A-Za-z]:[/\\]|[/\\]{2})') { throw 'Plugin data must be an absolute path.' }
$lock = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'runtime.lock')
$version, $uvVersion, $pythonVersion = $lock[0] -split ' '
$runtime = Join-Path $data $version
[IO.Directory]::CreateDirectory($runtime) | Out-Null
$uv = Join-Path $runtime 'uv.exe'
$python = Join-Path $runtime 'venv/Scripts/python.exe'
$launcher = Join-Path $PSScriptRoot 'runtime.py'
if (!(Test-Path -LiteralPath (Join-Path $runtime 'ready')) -or !(Test-Path -LiteralPath $python)) {
    if (!(Test-Path -LiteralPath $uv)) {
        $target = 'x86_64-pc-windows-msvc'
        if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -and $env:PROCESSOR_ARCHITEW6432 -ne 'AMD64') {
            throw 'AnyVFX managed setup requires Windows x64.'
        }
        $sha = ($lock | Where-Object { $_ -like "$target *" }) -split ' ' | Select-Object -Last 1
        $temp = Join-Path $runtime ('.uv-' + [Guid]::NewGuid().ToString('N'))
        [IO.Directory]::CreateDirectory($temp) | Out-Null
        try {
            $asset = "uv-$target.zip"
            $archive = Join-Path $temp $asset
            & curl.exe --fail --silent --show-error --location --retry 2 "https://github.com/astral-sh/uv/releases/download/$uvVersion/$asset" -o $archive
            if ($LASTEXITCODE -ne 0) { throw "Could not download $asset" }
            if ((Microsoft.PowerShell.Utility\Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $sha) {
                throw "Checksum mismatch for $asset"
            }
            Microsoft.PowerShell.Archive\Expand-Archive -LiteralPath $archive -DestinationPath $temp
            $exe = @(Get-ChildItem -LiteralPath $temp -Filter uv.exe -Recurse -File)
            if ($exe.Count -ne 1) { throw "Unexpected contents in $asset" }
            try { [IO.File]::Move($exe[0].FullName, $uv) }
            catch [IO.IOException] { if (!(Test-Path -LiteralPath $uv)) { throw } }
        } finally {
            Remove-Item -LiteralPath $temp -Recurse -Force
        }
    }
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $runtime 'python'
    $env:UV_CACHE_DIR = Join-Path $runtime 'uv-cache'
    & $uv run --no-project --no-config --managed-python --python $pythonVersion -- python -I $launcher $runtime @toolArgs
} else {
    & $python -I $launcher $runtime @toolArgs
}
exit $LASTEXITCODE
