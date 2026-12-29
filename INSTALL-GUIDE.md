# Windows installation guide

For the exact commands and the complete procedure used on the test phone,
see the [detailed Mi 4 VN walkthrough](docs/mi4-vn-walkthrough.md).

This port was tested on a 16 GB Mi 4 LTE that already ran Windows 10 Mobile. Check the hardware variant before proceeding. The Lumia 930 version shown by Windows comes from the donor OS.

## Get the files

- For a prebuilt package, obtain the ROM ZIP and its SHA-256 checksum from the distributor. Verify the ZIP and extract it to a short path without spaces, such as `C:\Mi4ROM`.
- For a source build, obtain the Mi 4 and Lumia 930 FFUs listed in [README.md](README.md). Build on Linux or WSL 2. The packaged Windows workflow requires the extracted Windows EDL layout with `rawprogram0.xml`, `segments.json`, and 29 segment files.
- On Windows, install the Qualcomm QDLoader 9008 driver and make sure the signed Mi 4 Firehose programmer and the Qualcomm utilities are available.

## Open the PowerShell menu

From the source directory in Windows PowerShell, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\setup-menu.ps1
```

Use options 1 through 5 in order. The menu performs read-only checks on the ROM files, USB connection, and backup. It guides the flashing procedure without sending a write command.

## 3. Back up, flash, and verify

1. Shut down the phone. Hold volume down and power to enter EDL. Connect USB, then use option 2 to check the COM port.
2. Make a full eMMC backup of this same phone before writing. Use the upstream Linux backup workflow in [README.md](README.md), or the Qualcomm Windows tools with the Mi 4 programmer to read eMMC LUN 0, sector 0, for 30,777,344 sectors of 512 bytes. Save it as `emmc.img`. If the backup tool hasn't generated a SHA-256 file, run the following from the backup directory:

   ```powershell
   (Get-FileHash -LiteralPath .\emmc.img -Algorithm SHA256).Hash |
       Set-Content -LiteralPath .\emmc.img.sha256 -Encoding ASCII
   ```

   Run option 3. This verifies the file, but cannot prove that it came from the connected phone.
3. In a fresh EDL session, use `QSaharaServer.exe` to send the original Mi 4 programmer. If the backup left Firehose running, continue in that session.
4. Prepare the Windows loader plan by making each `filename` in `rawprogram0.xml` an absolute path to its matching segment. Keep all sector values unchanged. Run `fh_loader.exe` with the plan and `--simulate --noreset --noprompt` and confirm it processes all 29 entries.
5. After confirming the target and the backup, run the plan on the detected COM port using `--memoryname=eMMC --noreset --noprompt`. **This overwrites Data.**
6. Read back each written range from LUN 0 using the start and sector count in `segments.json`. Compare the results with their SHA-256 hashes. If any differ, leave the phone in EDL. Send a Firehose reset only after all 29 match.

## 4. First boot

Complete setup and test USB, navigation-key vibration, calls, Wi-Fi, Bluetooth, camera and charging. Navigation-key vibration was confirmed after applying the Mi 4 settings to a running VN installation. A fresh flash of the packaged haptics build has not been tested. VoLTE and RCS have not been ported.
