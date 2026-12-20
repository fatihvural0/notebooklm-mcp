# NotebookLM MCP kurulumu (Windows). Bu klasörde çalıştır:
#   powershell -ExecutionPolicy Bypass -File .\kur.ps1
param(
    [switch]$GirisAtla,   # Google girişini atla (sonra: .venv\Scripts\python.exe giris.py)
    [switch]$KayitAtla    # Claude'a ekleme adımını atla
)
$ErrorActionPreference = 'Continue'
$env:PYTHONUTF8 = '1'
$kok = $PSScriptRoot
Set-Location -LiteralPath $kok

function Stop-Kurulum($mesaj) {
    Write-Host "HATA: $mesaj" -ForegroundColor Red
    exit 1
}

# 1) Python 3.10 ya da üstü
$surum = 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'
$python = $null
$ek = @()
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 -c $surum 2>$null
    if ($LASTEXITCODE -eq 0) { $python = 'py'; $ek = @('-3') }
}
if (-not $python -and (Get-Command python -ErrorAction SilentlyContinue)) {
    & python -c $surum 2>$null
    if ($LASTEXITCODE -eq 0) { $python = 'python' }
}
if (-not $python) {
    Stop-Kurulum 'Python 3.10 ya da üstü bulunamadı. Kur: winget install Python.Python.3.12  (sonra PowerShell''i kapatıp yeniden aç).'
}

Write-Host '1/4  Python ortamı ve paketler hazırlanıyor (birkaç dakika sürebilir)...'
$venvPy = Join-Path $kok '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPy)) {
    & $python @ek -m venv .venv
    if ($LASTEXITCODE -ne 0) { Stop-Kurulum 'Sanal Python ortamı kurulamadı.' }
}
& $venvPy -m pip install --disable-pip-version-check --quiet -r requirements.txt
if ($LASTEXITCODE -ne 0) { Stop-Kurulum 'Gerekli paketler kurulamadı (internet bağlantısını kontrol et).' }

Write-Host '2/4  Google Chrome aranıyor...'
& $venvPy -c 'import tarayici; print(tarayici.chrome_yolu())'
if ($LASTEXITCODE -ne 0) { Stop-Kurulum 'Google Chrome bulunamadı. Kur: winget install Google.Chrome' }

Write-Host '3/4  Google girişi'
if ($GirisAtla) {
    Write-Host '     atlandı (sonra: .venv\Scripts\python.exe giris.py)'
} else {
    & $venvPy giris.py
    Read-Host '     Açılan pencerede Google''a gir, defter listesi görününce pencereyi kapat, sonra burada Enter''a bas' | Out-Null
}

Write-Host '4/4  Claude''a ekleniyor...'
$sunucu = Join-Path $kok 'sunucu.py'
$ayar = @{ mcpServers = @{ notebooklm = @{ command = $venvPy; args = @($sunucu) } } } | ConvertTo-Json -Depth 5
if ($KayitAtla) {
    Write-Host '     atlandı'
} elseif (Get-Command claude -ErrorAction SilentlyContinue) {
    & claude mcp add notebooklm -s user '--' $venvPy $sunucu
    if ($LASTEXITCODE -ne 0) {
        Write-Host '     Eklenemedi. Zaten ekliyse önce: claude mcp remove notebooklm -s user  sonra bu betiği yeniden çalıştır.' -ForegroundColor Yellow
    }
} else {
    Write-Host '     "claude" komutu yok. Claude masaüstü uygulamasında Settings > Developer > Edit Config ile açılan dosyaya şunu ekle:'
    Write-Host $ayar
}
Write-Host 'Bitti. Claude''u tamamen kapatıp yeniden aç ve "NotebookLM defterlerimi listele" de.' -ForegroundColor Green
