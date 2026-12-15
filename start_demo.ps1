param(
    [switch]$SkipPipeline
)

$ErrorActionPreference = 'Stop'

$projectRoot = $PSScriptRoot
$aiModelDirectory = Join-Path $projectRoot 'AI_Model'
$frontendDirectory = Join-Path $projectRoot 'Frontend'
$backendDirectory = Join-Path $projectRoot 'Backend'
$modelMetadataPath = Join-Path $aiModelDirectory 'pricing\artifacts\model_metadata.json'
$cleanedDatasetPath = Join-Path $aiModelDirectory 'pricing\data\cleaned_dataset.csv'

if ($SkipPipeline) {
    foreach ($artifactPath in @($modelMetadataPath, $cleanedDatasetPath)) {
        if (-not (Test-Path $artifactPath -PathType Leaf)) {
            throw "Cannot skip the AI pipeline; required pricing artifact is missing: $artifactPath"
        }
    }
}
else {
    $env:EXTRACT_USE_LLM = '0'
    Push-Location $aiModelDirectory
    try {
        python -u run_pipeline.py
        if ($LASTEXITCODE -ne 0) {
            throw "AI_Model pipeline failed with exit code $LASTEXITCODE."
        }
    }
    finally {
        Pop-Location
    }
}

$env:EXPO_PUBLIC_API_URL = 'http://localhost:8000/api/v1'
Push-Location $frontendDirectory
try {
    npx expo export --platform web --output-dir dist
    if ($LASTEXITCODE -ne 0) {
        throw "Frontend web export failed with exit code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}

Push-Location $backendDirectory
try {
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
    if ($LASTEXITCODE -ne 0) {
        throw "Backend server stopped with exit code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
