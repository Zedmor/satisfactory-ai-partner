# Clones the upstream projects studied in docs/ into references/ (gitignored).
$ErrorActionPreference = "Stop"
$root = Join-Path $PSScriptRoot "..\references"
New-Item -ItemType Directory -Force -Path $root | Out-Null
$repos = @(
  "StuartMeeks/ficsit-foreman",
  "uniqueSimon/FactorySpawner",
  "mike623/factory-archive",
  "featheredtoast/satisfactory-monitoring",
  "etothepii4/satisfactory-file-parser",
  "ftovaro/satisfactory-blueprints",
  "Fade97/satisfactory-logistics-map",
  "porisius/FicsitRemoteMonitoring"
)
foreach ($r in $repos) {
  $dest = Join-Path $root ($r.Split("/")[1])
  if (Test-Path $dest) { Write-Host "skip $r (exists)"; continue }
  git clone --filter=blob:none "https://github.com/$r.git" $dest
}
