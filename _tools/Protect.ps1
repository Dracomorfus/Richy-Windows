$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
$bytes = [Convert]::FromBase64String($request.data)
$scope = [Security.Cryptography.DataProtectionScope]::CurrentUser
if ($request.mode -eq 'save') {
    $out = [Security.Cryptography.ProtectedData]::Protect($bytes,$null,$scope)
} elseif ($request.mode -eq 'read') {
    $out = [Security.Cryptography.ProtectedData]::Unprotect($bytes,$null,$scope)
} else { throw 'Unknown vault operation' }
@{data=[Convert]::ToBase64String($out)} | ConvertTo-Json -Compress
