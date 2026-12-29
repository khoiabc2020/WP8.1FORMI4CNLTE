# Mi 4 LTE Windows Phone 8.1 VN walkthrough

This is the procedure used on the 16 GB Mi 4 LTE test phone. It started with
Windows 10 Mobile installed. The base VN build 14234 was flashed from Windows,
all 29 written ranges matched on readback, and the phone booted. We then
applied the Mi 4 key-vibration settings to the running phone and tested them.
The later ZIP includes those settings and has verified hashes. A fresh flash
of that complete ZIP has not been tested.

## 1. Choose your path

| Goal | What you need |
| --- | --- |
| Flash the prebuilt ZIP | Windows, Qualcomm QDLoader 9008 driver, the ZIP and its SHA-256 checksum |
| Rebuild the ROM | Linux or Ubuntu on WSL 2, both source FFUs, and the original Mi 4 Firehose programmer |
| Fix key vibration on an existing port | Mass Storage and a copy of that phone's SYSTEM hive. See section 9 |

Use the compatible **16 GB Mi 4 LTE** with the Windows 10 Mobile boot
environment already installed. The test did not cover Mi 4 3G or other storage
variants. Keep the battery charged and use a reliable USB cable. Set aside
about 16 GB for the backup and 2 GB for flash readback, plus room for the ZIP
and extracted files. Keep backups private because they contain device data.

## 2. Verify and extract the prebuilt package

From the download folder in Windows PowerShell:

```powershell
$zip = Get-Item -LiteralPath '.\Mi4-WP81-14234-VN-Haptics-EDL.zip'
$expected = ((Get-Content -LiteralPath ($zip.FullName + '.sha256') -Raw).Trim() -split '\s+')[0]
if ((Get-FileHash -LiteralPath $zip.FullName -Algorithm SHA256).Hash -ine $expected) {
    throw 'ZIP checksum mismatch.'
}
Expand-Archive -LiteralPath $zip.FullName -DestinationPath 'C:\Mi4ROM'
```

Use a new, short destination path without spaces. The extracted package has
`rawprogram0.xml`, `segments.json`, 29 segment files, `setup-menu.ps1` and a
`tools` directory containing the Qualcomm tools and Mi 4 programmer.
Skip to section 4 if you already have this package.

## 3. Build from FFUs when needed

Use Mi 4 Windows 10 Mobile **10586.1102** and Lumia 930 **RM-1045**
VN firmware **02540.00019.15236.45007**. Match the exact filenames and SHA-1
values in the [project README](../README.md). The original upstream
German build 14219 uses a different FFU pair.

On WSL, check that `wsl --list --verbose` shows Ubuntu running as version
**2**. Install the build packages in Ubuntu and keep the working directory
on the Linux filesystem. The two FFU inputs may stay on the Windows drive.

```bash
sudo apt-get update
sudo apt-get install -y ntfs-3g mtools dosfstools python3-hivex

MI4_INCLUDE_TOUCH_BUTTONS=1 MI4_WSL_MOUNT=1 bash build.sh --experimental-vn \
  "/path/to/10586.1102.3063.Retail.FFU" \
  "/path/to/RM1045_02540.00019.15236.45007_RETAIL_prod_signed_1020_026996_000-VN.ffu" \
  "$HOME/mi4-wp81-vn-haptics-build"
```

Run the command from the source directory. On native Linux, omit
`MI4_WSL_MOUNT=1` to use the default mount method. On WSL, it allows the
mount step to use sudo. The VN build also prepares the NTFS journal on a
checked copy of MainOS. These changes addressed the journal and `setgroups`
mount failures encountered on the test build.

Wait for `Done:`. The resulting `flash` directory contains a disk image and
an XML sector plan. Use [flash.sh](../flash.sh) with compatible Linux
`qdl` if following the Linux flashing path. For the Windows workflow,
use the prebuilt EDL ZIP or export the individual planned sector ranges
first. In the local workspace, we used
`Mi4-Toolkit/stage-mi4-windows.py --haptics <flash-directory>`. It verifies
the haptics settings and compares the new layout against the device backup.

## 4. Run the menu and detect EDL

```powershell
Set-Location -LiteralPath 'C:\Mi4ROM'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\setup-menu.ps1
```

Choose **1** and enter the extracted folder. The menu verifies all 29
segments. With the phone off, hold **Volume Down + Power**, then connect
it over USB. The screen may stay black. Choose **2** or check Device
Manager for **Qualcomm HS-USB QDLoader 9008** with USB ID `05c6:9008`.

Note the actual COM number. The test phone used **COM5**. The USB/IP handoff
to WSL lost the EDL device during attach on this PC. We used the native
Windows Qualcomm tools for the backup and flash.

## 5. Back up the device through Windows

Use an empty directory for the backup. Replace COM5 with the detected port.
From a fresh EDL session, load the original Mi 4 Firehose programmer:

```powershell
$rom = 'C:\Mi4ROM'
$backup = 'C:\Mi4Backup'
$port = '\\.\COM5'
$loader = Join-Path $rom 'tools\fh_loader.exe'
$sahara = Join-Path $rom 'tools\QSaharaServer.exe'
$programmer = Join-Path $rom 'tools\prog_emmc_firehose_8974.mbn'
New-Item -ItemType Directory -Path $backup -ErrorAction Stop | Out-Null
Copy-Item -LiteralPath $programmer -Destination $backup -ErrorAction Stop
Set-Location -LiteralPath $backup
& $sahara -p $port -s '13:prog_emmc_firehose_8974.mbn'
if ($LASTEXITCODE -ne 0) { throw 'Sahara failed.' }
```

Create a read plan for LUN 0. This reads the entire 16 GB eMMC:

```powershell
@'
<?xml version="1.0"?>
<data>
  <read SECTOR_SIZE_IN_BYTES="512" filename="emmc.img" num_partition_sectors="30777344" physical_partition_number="0" start_sector="0" />
</data>
'@ | Set-Content -LiteralPath .\read-emmc.xml -Encoding ASCII
& $loader "--port=$port" "--sendxml=$backup\read-emmc.xml" '--memoryname=eMMC' '--noreset' '--noprompt'
if ($LASTEXITCODE -ne 0) { throw 'Backup read failed.' }
if ((Get-Item -LiteralPath .\emmc.img).Length -ne 15758000128L) { throw 'Unexpected backup size.' }
(Get-FileHash -LiteralPath .\emmc.img -Algorithm SHA256).Hash |
    Set-Content -LiteralPath .\emmc.img.sha256 -Encoding ASCII
```

Use menu option **3** with the path to the backup. It checks the size, SHA-256
and primary/secondary GPT header locations. On the test phone we also checked
the GPT checksums and confirmed both partition tables matched. Keep the
backup from **this device**. A backup of Windows 10 Mobile will not contain
changes made later under Windows Phone 8.1.

## 6. Simulate the Windows flash plan

In the same PowerShell window, add absolute filenames for the Windows loader:

```powershell
Set-Location -LiteralPath $rom
[xml]$plan = Get-Content -LiteralPath .\rawprogram0.xml -Raw
foreach ($entry in $plan.data.program) {
    $entry.SetAttribute('filename', (Join-Path $rom $entry.filename))
}
$flashPlan = Join-Path $rom 'rawprogram-windows.xml'
$plan.Save($flashPlan)
& $loader "--sendxml=$flashPlan" '--memoryname=eMMC' '--simulate' '--noreset' '--noprompt'
if ($LASTEXITCODE -ne 0) { throw 'Simulation failed. Do not flash.' }
```

Confirm that the simulation processes all **29** entries successfully.
The test loader had trouble finding files through relative paths. Keep
each filename absolute. Leave all sector ranges and their order unchanged.
Simulation checks the loader plan. It cannot confirm that the phone boots.

## 7. Write, read back, and reset

Confirm the correct device still uses the selected COM port and that you
have its verified backup. **A full flash overwrites Data.** If Firehose
is still running after the backup, continue in that session. If the
phone has re-entered EDL, load the original programmer again first.

```powershell
if ((Read-Host 'Type FLASH to overwrite the phone Data partition') -cne 'FLASH') {
    throw 'Cancelled.'
}
& $loader "--port=$port" "--sendxml=$flashPlan" '--memoryname=eMMC' '--noreset' '--noprompt'
if ($LASTEXITCODE -ne 0) { throw 'Flash failed. Keep the phone in EDL.' }
```

Read back precisely the ranges that were written. Work from the ROM
directory and move previous readback files aside before starting:

```powershell
if (Get-ChildItem -LiteralPath $rom -Filter 'verify-segment-*.bin' -File) {
    throw 'Existing readback files found.'
}
$segments = Get-Content -LiteralPath .\segments.json -Raw | ConvertFrom-Json
$lines = foreach ($segment in $segments) {
    '<read SECTOR_SIZE_IN_BYTES="512" filename="verify-{0}" num_partition_sectors="{1}" physical_partition_number="0" start_sector="{2}" />' -f $segment.file,$segment.sectors,$segment.start
}
$readPlan = Join-Path $rom 'readback-windows.xml'
@('<data>') + $lines + @('</data>') | Set-Content -LiteralPath $readPlan -Encoding ASCII
& $loader "--port=$port" "--sendxml=$readPlan" '--memoryname=eMMC' '--noreset' '--noprompt'
if ($LASTEXITCODE -ne 0) { throw 'Readback failed. Keep the phone in EDL.' }
foreach ($segment in $segments) {
    $file = Get-Item -LiteralPath ('verify-' + $segment.file) -ErrorAction Stop
    if ($file.Length -ne ([long]$segment.sectors * 512) -or
        (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -ine $segment.sha256) {
        throw "Readback mismatch: $($segment.file). Keep the phone in EDL."
    }
}
Write-Output "Verified $($segments.Count) segments."
```

After **29/29** match, restart from Firehose:

```powershell
& $loader "--port=$port" '--memoryname=eMMC' '--nop' '--reset' '--noprompt'
```

Allow time for first boot. Windows can show **Lumia 930 (RM-1045)** over
USB because the OS came from that device.

## 8. Check the running phone

Finish setup and test USB MTP, the three navigation keys, Wi-Fi, SIM, calls,
SMS, mic, speaker, camera, Bluetooth, sensors and charging. Test call and
notification vibration separately. VoLTE and RCS have not been ported.
The SDK app installation test returned `Device is developer locked`.
EDL or Mass Storage access did not change that status.

If the Nokia **Touch vibration** page hangs while requesting a restart,
hold Power for a forced restart. Its reboot action calls the Nokia toolkit
service, which is disabled in this port. The key settings can be tested
without using that toggle.

## 9. How we fixed an existing installation

The original port already included the Mi 4 Qualcomm vibration driver.
The phone still had the Lumia button settings. We copied the Mi 4 values
under `SYSTEM\Touch\Buttons` from the verified haptics build.

1. Enter BDS from power-off with **Volume Up + Power**, then select **Mass
   Storage**. Windows should expose a **MainOS** volume. Cancel prompts
   to initialize, format or repair the drive.
2. From elevated PowerShell, use Robocopy backup mode to copy `SYSTEM`,
   `SYSTEM.LOG1` and `SYSTEM.LOG2` from `Windows\System32\config` into
   a new local backup folder. Confirm the actual drive letter first.
3. Use [prepare_haptics_hive.py](../scripts/prepare_haptics_hive.py) in Ubuntu
   with three arguments: the saved live SYSTEM file, the haptics build's
   `hybrid/system`, and a new output path. The helper checks the source values
   and confirms that only the button branch changes.
4. We copied the verified hive back to the **same** phone, read it back
   and compared the hashes, then restarted. Key vibration worked after
   boot. No Data partition was flashed in this test.

Keep the original hives and logs available in case you need to undo the
change. A full flash and this single-hive update are separate procedures.

## 10. Archive the result

Keep the ROM ZIP, checksum and verified device backup. Once readback has
passed, the duplicate `verify-segment-*.bin` files and transfer logs can be
removed. Keep recovery files somewhere private. The GitHub repo should hold
the source, documentation and licence. Only attach a firmware ZIP to a
Release if you have permission to distribute its firmware and utilities.
