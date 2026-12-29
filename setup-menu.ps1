param(
    [string]$PackagePath,
    [string]$BackupPath,
    [switch]$CheckPackage
)

$ErrorActionPreference = 'Stop'
$guide = Join-Path $PSScriptRoot 'INSTALL-GUIDE.md'
$diskSectors = 30777344L

function Get-RomPackage {
    param([string]$Path)
    $folder = Get-Item -LiteralPath $Path
    if (-not $folder.PSIsContainer) { throw 'Select the extracted ROM directory.' }
    $manifest = Get-Content -LiteralPath (Join-Path $folder.FullName 'segments.json') -Raw |
        ConvertFrom-Json
    $xml = [xml](Get-Content -LiteralPath (Join-Path $folder.FullName 'rawprogram0.xml') -Raw)
    $programs = @($xml.DocumentElement.ChildNodes | Where-Object NodeType -eq 'Element')
    if ($xml.DocumentElement.Name -cne 'data' -or $manifest.Count -ne 29 -or $programs.Count -ne 29) {
        throw 'Expected 29 ROM segments in the manifest and XML.'
    }
    $ranges = @()
    for ($index = 0; $index -lt $manifest.Count; $index++) {
        $item = $manifest[$index]
        $program = $programs[$index]
        $name = 'segment-{0:00}.bin' -f $index
        $start = [long]$item.start
        $length = [long]$item.sectors
        if ($item.file -cne $name -or $item.sha256 -notmatch '^[a-f0-9]{64}$' -or
            $program.LocalName -cne 'program' -or $program.filename -cne $name -or
            $program.SECTOR_SIZE_IN_BYTES -ne '512' -or $program.sparse -cne 'false' -or
            $program.physical_partition_number -ne '0' -or $program.file_sector_offset -ne '0' -or
            $program.start_sector -notmatch '^\d+$' -or $program.num_partition_sectors -notmatch '^\d+$' -or
            [long]$program.start_sector -ne $start -or [long]$program.num_partition_sectors -ne $length -or
            $start -lt 0 -or $length -lt 1 -or $start -ge $diskSectors -or $length -gt ($diskSectors - $start)) {
            throw "Invalid flash entry for $name."
        }
        $end = $start + $length
        if (@($ranges | Where-Object { $start -lt $_.End -and $_.Start -lt $end }).Count) {
            throw "Overlapping flash entry for $name."
        }
        $ranges += [pscustomobject]@{Start=$start; End=$end}
        $file = Get-Item -LiteralPath (Join-Path $folder.FullName $name)
        if ($file.Length -ne $length * 512L -or
            (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -ine $item.sha256) {
            throw "Length or checksum mismatch for $name."
        }
    }
    $folder.FullName
}

function Get-EdlPort {
    $devices = @(pnputil.exe /enum-devices /connected | Out-String |
        Select-String -Pattern 'VID_05C6&PID_9008[^\r\n]*\r?\n[^\r\n]*\((COM\d+)\)' -AllMatches |
        ForEach-Object Matches)
    if ($devices.Count -ne 1) {
        throw 'Connect exactly one Qualcomm QDLoader 9008 device with its Windows COM driver installed.'
    }
    $devices[0].Groups[1].Value
}

function Test-PhoneBackup {
    param([string]$Path)
    $file = Get-Item -LiteralPath $Path
    $sum = (Get-Content -LiteralPath ($file.FullName + '.sha256') -Raw).Trim()
    if ($file.Length -ne $diskSectors * 512L -or
        $sum -notmatch '^([0-9a-fA-F]{64})(?:\s|$)' -or
        (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -ine $Matches[1]) {
        throw 'The backup size or checksum does not match.'
    }
    $stream = [IO.File]::OpenRead($file.FullName)
    try {
        foreach ($sector in @(1L, ($diskSectors - 1))) {
            $stream.Position = $sector * 512
            $header = New-Object byte[] 512
            $alternate = if ($sector -eq 1) { $diskSectors - 1 } else { 1L }
            if ($stream.Read($header, 0, 512) -ne 512 -or
                [Text.Encoding]::ASCII.GetString($header, 0, 8) -ne 'EFI PART' -or
                [BitConverter]::ToUInt64($header, 24) -ne $sector -or
                [BitConverter]::ToUInt64($header, 32) -ne $alternate) {
                throw 'The backup does not have the expected primary and secondary GPT headers.'
            }
        }
    } finally { $stream.Dispose() }
    $file.FullName
}

if ($CheckPackage) {
    if (-not $PackagePath) { throw 'Use -CheckPackage with -PackagePath.' }
    Write-Output ('Verified 29 ROM segments in ' + (Get-RomPackage $PackagePath))
    return
}

$verifiedPackage = $null
$verifiedPort = $null
$verifiedBackup = $null
while ($true) {
    Write-Host @'

Mi 4 LTE | Windows Phone 8.1 setup guide
  1  Verify the extracted ROM
  2  Detect the EDL 9008 COM port
  3  Verify an eMMC backup
  4  Show the flash and readback steps
  5  Show the first-boot checklist
  0  Exit
'@
    $choice = Read-Host 'Choose a number'
    try {
        switch ($choice) {
            '0' { return }
            '1' {
                $verifiedPackage = $null
                if (-not $PackagePath) { $PackagePath = (Read-Host 'Extracted ROM folder').Trim('"') }
                $verifiedPackage = Get-RomPackage $PackagePath
                Write-Host "Verified all 29 ROM segments: $verifiedPackage"
            }
            '2' {
                $verifiedPort = $null
                $verifiedPort = Get-EdlPort
                Write-Host "Qualcomm EDL device found on $verifiedPort. Confirm it is the intended Mi 4."
            }
            '3' {
                $verifiedBackup = $null
                Write-Host 'Use an eMMC backup made from this phone. See INSTALL-GUIDE.md for the backup procedure.'
                if (-not $BackupPath) { $BackupPath = (Read-Host 'Path to emmc.img').Trim('"') }
                $verifiedBackup = Test-PhoneBackup $BackupPath
                Write-Host "Backup size, GPT header locations and SHA-256 verified: $verifiedBackup"
            }
            '4' {
                if (-not ($verifiedPackage -and $verifiedPort -and $verifiedBackup)) {
                    throw 'Complete steps 1, 2 and 3 in this session first.'
                }
                if ((Get-EdlPort) -ne $verifiedPort) { throw 'The EDL port changed. Run steps 2 and 3 again.' }
                Write-Host 'Confirm the phone is a compatible 16 GB Mi 4 LTE with a Windows 10 Mobile base.'
                Write-Host 'Confirm that the backup came from this device. A complete flash overwrites Data.'
                Write-Host 'Follow the Sahara/Firehose procedure in section 3. Simulate before writing, then read back and compare all 29 segments before resetting.'
                Write-Host "Guide: $guide"
            }
            '5' {
                Write-Host 'Confirm Windows Phone boots and connects over USB. Test Back, Start and Search vibration, then Wi-Fi, calls, SMS, audio, camera, Bluetooth and charging.'
            }
            default { Write-Host 'Choose 0 through 5.' }
        }
    } catch {
        if ($choice -eq '1') { $PackagePath = $null }
        if ($choice -eq '3') { $BackupPath = $null }
        Write-Host $_.Exception.Message -ForegroundColor Yellow
    }
}
