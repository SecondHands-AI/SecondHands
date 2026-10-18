param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('01', '02', '03')]
    [string]$Variant,
    [string]$KeyFile
)

$ErrorActionPreference = 'Stop'
$specPath = Join-Path $PSScriptRoot 'prompts.json'
$spec = [IO.File]::ReadAllText($specPath) | ConvertFrom-Json
$design = $spec.variants | Where-Object { $_.id -eq $Variant }
$outputPath = Join-Path $PSScriptRoot $design.output
$receiptPath = [IO.Path]::ChangeExtension($outputPath, '.json')
$requestPath = [IO.Path]::ChangeExtension($outputPath, '.request.json')

# A request marker prevents a silent retry after an uncertain or billed request.
foreach ($existingPath in @($outputPath, $receiptPath, $requestPath)) {
    if (Test-Path -LiteralPath $existingPath) {
        throw 'An output or request record already exists. Inspect it before explicitly deciding whether to retry.'
    }
}

if ([string]::IsNullOrWhiteSpace($env:OPENAI_API_KEY)) {
    $env:OPENAI_API_KEY = [Environment]::GetEnvironmentVariable('OPENAI_API_KEY', 'User')
}
if ([string]::IsNullOrWhiteSpace($env:OPENAI_API_KEY)) {
    $env:OPENAI_API_KEY = [Environment]::GetEnvironmentVariable('OPENAI_API_KEY', 'Machine')
}
if ([string]::IsNullOrWhiteSpace($env:OPENAI_API_KEY) -and $KeyFile) {
    # Read just the named assignment. Never execute a dotenv file as shell code.
    $keyLine = [IO.File]::ReadAllLines($KeyFile) |
        Where-Object { $_ -match '^\s*(?:export\s+)?OPENAI_API_KEY\s*=' } |
        Select-Object -First 1
    if ($keyLine) {
        $keyValue = ($keyLine -replace '^\s*(?:export\s+)?OPENAI_API_KEY\s*=\s*', '').Trim().Trim([char]34, [char]39)
        if ($keyValue -match '^sk-[A-Za-z0-9_-]{20,}$') {
            $env:OPENAI_API_KEY = $keyValue
        }
    }
}
if ([string]::IsNullOrWhiteSpace($env:OPENAI_API_KEY)) {
    throw 'OPENAI_API_KEY is unavailable. Configure it locally; never paste a key into chat.'
}

$cli = (Get-Command openai -ErrorAction Stop).Source
$cliVersion = (& $cli --version | Out-String).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Could not verify the OpenAI CLI version.' }
$fullPrompt = $spec.shared_prompt + "`n`nVariant direction:`n" + $design.prompt
$cliArgs = @(
    'images', 'generate',
    '--model', $spec.requested_model,
    '--prompt', $fullPrompt,
    '--quality', $spec.quality,
    '--size', $spec.size,
    '--output-format', $spec.output_format,
    '-n', '1',
    '--format', 'json'
)

$request = [ordered]@{
    variant = $Variant
    requested_model = $spec.requested_model
    cli_version = $cliVersion
    requested_at_utc = [DateTime]::UtcNow.ToString('o')
    output_path = $design.output
    size = $spec.size
    quality = $spec.quality
    status = 'submitted'
}
$utf8 = New-Object Text.UTF8Encoding($false)
[IO.File]::WriteAllText($requestPath, ($request | ConvertTo-Json -Depth 8), $utf8)

# Keep the API response and its base64 image in memory, never in console logs.
$apiOutput = & $cli @cliArgs
$apiExit = $LASTEXITCODE
if ($apiExit -ne 0) {
    $request.status = 'failed_or_uncertain'
    [IO.File]::WriteAllText($requestPath, ($request | ConvertTo-Json -Depth 8), $utf8)
    throw "Image request exited with code $apiExit. It has not been resubmitted."
}
$response = ($apiOutput -join "`n") | ConvertFrom-Json
if (-not $response.data -or -not $response.data[0].b64_json) {
    throw 'The API response did not contain an image. Inspect the request before deciding whether to retry.'
}
[IO.File]::WriteAllBytes($outputPath, [Convert]::FromBase64String($response.data[0].b64_json))
$receipt = [ordered]@{
    variant = $Variant
    name = $design.name
    requested_model = $spec.requested_model
    cli_version = $cliVersion
    saved_at_utc = [DateTime]::UtcNow.ToString('o')
    api_created = $response.created
    output_path = $design.output
    size = $spec.size
    quality = $spec.quality
    usage = $response.usage
    prompt_source = 'prompts.json'
    image_sha256 = (Get-FileHash -LiteralPath $outputPath -Algorithm SHA256).Hash.ToLowerInvariant()
    status = 'generated; visual review pending'
}
[IO.File]::WriteAllText($receiptPath, ($receipt | ConvertTo-Json -Depth 10), $utf8)
$request.status = 'completed'
[IO.File]::WriteAllText($requestPath, ($request | ConvertTo-Json -Depth 8), $utf8)
Write-Output ([pscustomobject]@{variant = $Variant; output = $design.output; requested_model = $spec.requested_model; bytes = (Get-Item -LiteralPath $outputPath).Length} | ConvertTo-Json)
