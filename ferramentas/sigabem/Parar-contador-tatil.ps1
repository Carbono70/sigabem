$ErrorActionPreference='Stop'
$taskUrl='http://127.0.0.1:8766'
try{
    $reply=Invoke-RestMethod -Uri "$taskUrl/api/status" -TimeoutSec 2
    if($reply.app -ne 'contador-tatil'){throw 'O serviço nesta porta não é o contador.'}
    Invoke-RestMethod -Uri "$taskUrl/api/shutdown" -Method Post -Headers @{'X-Local-Token'=$reply.token} | Out-Null
    Write-Host 'Contador encerrado.'
}catch{Write-Host 'O contador não está ativo ou não pôde ser encerrado.'}
