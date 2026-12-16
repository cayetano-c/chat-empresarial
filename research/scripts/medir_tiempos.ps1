# medir_tiempos.ps1 - Mide tiempos de respuesta del Chat Empresarial (Estadistica, RF-EST-01)
# Uso (PowerShell, en la laptop cliente):
#   powershell -ExecutionPolicy Bypass -File .\medir_tiempos.ps1 -Sede B
# Repetir con la laptop conectada a la Sede A:  -Sede A
# Resultado: tiempos_sedeA.csv o tiempos_sedeB.csv en la carpeta actual.

param(
    [Parameter(Mandatory = $true)][ValidateSet("A", "B")][string]$Sede,
    [string]$ChatHost = "10.10.20.2",
    [int]$ChatPort = 8080,
    [string]$AuthHost = "10.10.20.3",
    [int]$AuthPort = 8000,
    [string]$Usuario = "ana",
    [string]$Destino = "luis",
    [int]$Repeticiones = 30,
    [int]$PausaMs = 1000
)

$ErrorActionPreference = "Stop"
$authUrl = "http://${AuthHost}:${AuthPort}"
$chatUrl = "http://${ChatHost}:${ChatPort}"
$archivo = "tiempos_sede$Sede.csv"

# 1) Login (no se mide; solo para obtener el token)
$sec = Read-Host "Clave de $Usuario" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
$clave = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
$cuerpoLogin = @{ username = $Usuario; password = $clave } | ConvertTo-Json
$resp = Invoke-RestMethod -Method Post -Uri "$authUrl/auth/login" -ContentType "application/json" -Body $cuerpoLogin
$clave = $null
$headers = @{ Authorization = "Bearer " + $resp.access_token }
Write-Host "Sesion iniciada como $Usuario. Midiendo $Repeticiones repeticiones en la Sede $Sede..."

function Medir([string]$metodo, [string]$url, [string]$body) {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $codigo = 0
    try {
        if ($metodo -eq "POST") {
            $r = Invoke-WebRequest -UseBasicParsing -Method Post -Uri $url -Headers $headers -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
        } else {
            $r = Invoke-WebRequest -UseBasicParsing -Method Get -Uri $url -Headers $headers
        }
        $codigo = [int]$r.StatusCode
    } catch {
        if ($_.Exception.Response) { $codigo = [int]$_.Exception.Response.StatusCode } else { $codigo = 0 }
    }
    $sw.Stop()
    return @($codigo, [Math]::Round($sw.Elapsed.TotalSeconds, 4))
}

# Calentamiento (no se guarda)
[void](Medir "GET" "$authUrl/health" "")

$filas = New-Object System.Collections.Generic.List[string]
$filas.Add("n,sede,operacion,codigo,segundos,fecha_hora")
for ($i = 1; $i -le $Repeticiones; $i++) {
    $ahora = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $m = Medir "GET" "$authUrl/health" ""
    $filas.Add("$i,$Sede,health,$($m[0]),$($m[1]),$ahora")
    $cuerpo = @{ to = $Destino; text = "Medicion $i desde la Sede $Sede" } | ConvertTo-Json
    $m = Medir "POST" "$chatUrl/api/mensajes" $cuerpo
    $filas.Add("$i,$Sede,enviar,$($m[0]),$($m[1]),$ahora")
    $m = Medir "GET" "$chatUrl/api/historial?con=$Destino" ""
    $filas.Add("$i,$Sede,historial,$($m[0]),$($m[1]),$ahora")
    Write-Host "  repeticion $i de $Repeticiones"
    Start-Sleep -Milliseconds $PausaMs
}
$filas | Out-File -Encoding ascii $archivo

try { Invoke-RestMethod -Method Post -Uri "$authUrl/auth/logout" -Headers $headers | Out-Null } catch {}
Write-Host "Listo: $archivo ($($Repeticiones * 3) mediciones). Subelo a research/data/."
