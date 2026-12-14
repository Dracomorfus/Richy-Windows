$ErrorActionPreference = 'Stop'
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
if ($request.reason -eq 'question') { [System.Media.SystemSounds]::Question.Play() }
else { [System.Media.SystemSounds]::Asterisk.Play() }
'{}'
