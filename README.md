# Windows Phone 8.1 VN for Xiaomi Mi 4 LTE

This port runs Windows Phone 8.1 Update 1 (build 14234) on a 16 GB Xiaomi Mi 4 LTE with Windows 10 Mobile base firmware. It combines the Vietnamese Lumia 930 system with Mi 4 hardware support. The Windows device name may appear as Lumia 930.

## Start here

See the [full walkthrough](docs/mi4-vn-walkthrough.md) for the Windows
backup, flash, readback, and navigation-key fix used on the test phone.

- **Install on Windows:** follow the [installation guide](INSTALL-GUIDE.md) and use the numbered `setup-menu.ps1` menu. A prebuilt EDL ZIP can be flashed from Windows without WSL. The menu checks the package, COM port, and backup, and guides the manual flash procedure.
- **Build from FFUs:** use the Linux build instructions below. The source repository does not include ROMs or device backups.
- **Back up first:** a full flash overwrites the Data partition. Keep a verified eMMC backup of the exact phone you are working on.

## What has been tested

| Feature | Result |
| --- | --- |
| VN build 14234 and first boot | Working on one 16 GB Mi 4 LTE test unit |
| Windows EDL write and readback | All 29 segments matched on the base VN build |
| USB MTP and Mass Storage | Confirmed on the test unit |
| Navigation-key vibration | Working after applying the original Mi 4 button settings to the running system |
| Packaged haptics image | Build and segment checks passed. A fresh flash of the complete ZIP has not been tested |
| Call and notification vibration, Wi-Fi, SIM, camera, Bluetooth and charging | Individual results still need confirmation on the VN build |
| VoLTE and RCS | Not ported |

The upstream screenshots below show the earlier **build 14219**, before the VN 14234 update.

| Start screen | About |
|---|---|
| <img src="docs/images/start.jpg" width="420" alt="White Xiaomi Mi 4 showing the Windows Phone 8.1 Start screen with live tiles in Vietnamese"> | <img src="docs/images/about.jpg" width="420" alt="About page on the Mi 4: OS version 8.10.14219.341, SoC version 8974, resolution 1080x1920"> |
| **Settings** | **More information** |
| <img src="docs/images/settings.jpg" width="420" alt="Windows Phone 8.1 system settings list on the Mi 4"> | <img src="docs/images/more-info.jpg" width="420" alt="More information page on the Mi 4: Lumia Denim, 2 GB RAM, RM-1045"> |

## Build from source

Use Linux or Ubuntu on WSL 2 with Python 3, ntfs-3g, mtools, dosfstools and python3-hivex. Reserve approximately 25 GB for build files and another 16 GB for a full backup.

| Input | SHA-1 |
| --- | --- |
| Mi 4 `10586.1102.3063.Retail.FFU` | `c93f8f5a46c810b015dbe419674817d33e2237b4` |
| Lumia 930 VN `RM1045_02540.00019.15236.45007_RETAIL_prod_signed_1020_026996_000-VN.ffu` | `14c2b64b2d96fbadf56b53ee362dd9f82ad11b60` |

```bash
MI4_INCLUDE_TOUCH_BUTTONS=1 bash build.sh --experimental-vn \
  "/path/to/10586.1102.3063.Retail.FFU" \
  "/path/to/RM1045_02540.00019.15236.45007_RETAIL_prod_signed_1020_026996_000-VN.ffu" \
  work-vn
```

In WSL, set `MI4_WSL_MOUNT=1` as well if using the mount workflow that calls sudo. The output is in `work-vn/flash/`. Copy the original Mi 4 `prog_emmc_firehose_8974.mbn` there for the Linux flashing workflow. The default build mode still supports the original FFU pair from the upstream project.

See [how the port works](docs/how-it-works.md) and the [installation guide](INSTALL-GUIDE.md). Report the Mi 4 variant, ROM build and steps to reproduce when filing an issue.

## Credit and license

Based on [namvunhatle/mi4-wp81](https://github.com/namvunhatle/mi4-wp81). Scripts are available under the [MIT license](LICENSE). Windows Phone, Lumia and Xiaomi are trademarks of their owners.
