# Prints one JSON line per second with the CPU, memory, GPU and NPU utilization in percent.
# Reads Windows performance counters only; it never creates load. Needs an administrator
# account or a member of the "Performance Monitor Users" group.
$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'
$totalMB = (Get-CimInstance Win32_OperatingSystem).TotalVisibleMemorySize / 1KB
$paths = '\Processor(_Total)\% Processor Time', '\Memory\Available MBytes', '\GPU Engine(*)\Utilization Percentage'

function Percent($v) { [Math]::Round([Math]::Min(100.0, [Math]::Max(0.0, $v)), 1) }

# Like Task Manager, an adapter's utilization is its busiest engine type, summed over processes.
function Adapter($luid) {
  if (-not $luid) { return $null }
  $max = 0.0
  foreach ($k in $busy.Keys) { if ($k.StartsWith("$luid|")) { $max = [Math]::Max($max, $busy[$k]) } }
  Percent $max
}

while ($true) {
  # Get-Counter re-expands the wildcard on every call, so engines of newly started processes appear.
  $samples = (Get-Counter $paths -SampleInterval 1).CounterSamples
  $busy = @{}   # "luid|engine type" -> utilization summed over processes
  $types = @{}  # luid -> engine types seen on that adapter
  foreach ($s in $samples) {
    if ($s.InstanceName -match 'luid_0x[0-9a-f]+_(0x[0-9a-f]+)_phys_\d+_eng_\d+_engtype_(.+)$') {
      $luid = $Matches[1]
      $busy["$luid|$($Matches[2])"] += $s.CookedValue
      if (-not $types[$luid]) { $types[$luid] = @{} }
      $types[$luid][$Matches[2]] = $true
    }
  }
  # The NPU is the adapter whose only engine type is compute; the GPU is the adapter with video engines.
  # Adapter LUIDs change after a reboot, so they are found again on every sample.
  $npu = $types.Keys | Where-Object { $types[$_].Count -eq 1 -and $types[$_]['compute'] } | Select-Object -First 1
  $gpu = $types.Keys | Where-Object { @($types[$_].Keys) -match '^video' } | Select-Object -First 1
  $available = ($samples | Where-Object Path -like '*\available mbytes').CookedValue
  $line = [ordered]@{
    t   = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    cpu = Percent ($samples | Where-Object Path -like '*\% processor time').CookedValue
    mem = Percent (100 * (1 - $available / $totalMB))
    gpu = Adapter $gpu
    npu = Adapter $npu
  } | ConvertTo-Json -Compress
  [Console]::Out.WriteLine($line)
  [Console]::Out.Flush()
}
