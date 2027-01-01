# 🎮 GameSenseMonitor

![GitHub release](https://img.shields.io/github/v/release/virgile-crtl/GameSenseMonitor)
![GitHub License](https://img.shields.io/github/license/virgile-crtl/GameSenseMonitor)

A Python application that displays monitoring information on the **SteelSeries Arctis Nova Pro** headset screen using the GameSense SDK.

---

## ✨ Features

- Displays temperature data for **CPU**, **GPU**, **RAM**, and more.
- Choose the CPU, the GPU and their temperature sensor in the tray menu: **Headset screen → CPU / GPU**.
- Customizable display on the headset screen via the GameSense SDK.
- Lightweight and runs in the background.
- Built using [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor).

---

## 🖥️ Installation

👉 [**Download the latest release**](https://github.com/virgile-crtl/GameSenseMonitor/releases/latest)

> ⚠️ Please ensure that the **SteelSeries Engine** is installed and running.

When a new version is released, **Update available** appears at the top of the tray menu: click it to install the update
and restart the app. Your settings are kept.

---

## 🎛️ Sonar screen

GameSenseMonitor can serve a touch page to control SteelSeries Sonar (volumes, mutes, devices, presets) on a second screen.
Choose who can reach the pages in the tray menu: **Sonar screen → Local** (this PC only) or **Local network** (this PC and the network).
Several screens can be used at the same time.

- **Corsair Xeneon Edge**: display `http://127.0.0.1:8767/xeneon` in a Xeneon Edge widget.
- **PhoneBox**: choose **Local network**, add a web page widget with the URL `http://<PC IP>:8767/phonebox`, then set its **Widget appearance** to **Content only** so the rounded corners stay transparent. The page is then reachable from the network: open the port for your tablet only (administrator PowerShell):

  ```powershell
  New-NetFirewallRule -DisplayName "GameSenseMonitor Sonar" -Direction Inbound -Protocol TCP -LocalPort 8767 -RemoteAddress <tablet IP> -Action Allow
  ```

  For a small widget, use `http://<PC IP>:8767/phonebox-compact` instead: volumes, mutes and Game preset only.

  Windows may also ask whether to allow GameSenseMonitor on networks. Whatever you answer, that prompt creates rules for the whole
  program (Allow on every port, or Block) that override the rule above. Disable them:

  ```powershell
  Get-NetFirewallApplicationFilter -Program "*\GameSenseMonitor.exe" | Get-NetFirewallRule | Disable-NetFirewallRule
  ```

- **PhoneBox over USB**: **Local** is enough, with no firewall rule. Run this each time the tablet is plugged in (USB debugging
  enabled), then use `http://127.0.0.1:8767/phonebox` or `http://127.0.0.1:8767/phonebox-compact`:

  ```powershell
  adb reverse tcp:8767 tcp:8767
  ```

> ⚠️ In **Local network** mode, the firewall rule is the only protection. Without it, anyone on your network can control Sonar.
> Unlike PhoneBox itself (TLS + pairing key), the connection is neither encrypted nor authenticated.

### Device order

GameSenseMonitor keeps its own device order and exclusions for each channel, microphone included, because Sonar loses them
when Windows recreates a device. In the device menu of a channel (Xeneon and PhoneBox pages), **Gérer** changes the order and the exclusions.

- **Automatique**: the channel uses the first available device of its list, never an excluded one.
- **A device chosen by hand** is kept until it disappears, you choose **Automatique**, or the app restarts.
- It also works when **Sonar screen** is **Disabled**, but only in Sonar's Classic mode.

Turn it on in the tray menu: **Device switching → Enabled** (disabled by default). **Device switching → Manage devices** opens a page
to change the lists from this PC, even when **Sonar screen** is **Disabled**.

> ⚠️ Turn off Sonar's own switching first: **Sonar → select a device → Device Manager → Automatic backup device switch**.
> If both are on, GameSenseMonitor asks you to turn one off before it starts.

The lists are imported from Sonar at the first start, then saved in `assets/config/deviceLists.json`.

The port can be changed with `sonar_ui_port` in `assets/config/userConfig.json` (created the first time you change a
setting in the tray menu): restart the app, then use the new port in the widget URL and the firewall rule.

---

## 🧰 Prerequisites for development

- **Python 3.x**
- [SteelSeries Engine](https://steelseries.com/engine)
- [Nuitka](https://nuitka.net/) (for compilation)

---

## 🛠️ Build from source

1. Clone and navigate to the project directory:

   ```bash
   git clone https://github.com/virgile-crtl/GameSenseMonitor.git
   cd GameSenseMonitor
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. **Run without compiling** (from an administrator PowerShell, required to read CPU temperatures):

   ```powershell
   py src/main.py
   ```

   Stop it with `Ctrl+C` or **Quit** in the tray menu.

4. **Compile the application** using Nuitka:

   Before using the installer, compile the Python application into a standalone folder with the following command:

   ```bash
   py -m nuitka --standalone --windows-console-mode=disable \
     --include-data-files=assets/lib/LibreHardwareMonitorLib.dll=assets/lib/ \
     --include-data-files=assets/icons/appIcon.ico=assets/icons/ \
     --include-data-files=assets/config/appConfig.json=assets/config/ \
     --include-data-files=assets/web/sonar-xeneon.html=assets/web/ \
     --include-data-files=assets/web/sonar-phonebox.html=assets/web/ \
     --include-data-files=assets/web/sonar-phonebox-compact.html=assets/web/ \
     --include-data-files=assets/web/devices.html=assets/web/ \
     --follow-imports --windows-icon-from-ico=assets/icons/appIcon.ico \
     --windows-uac-admin --output-filename=GameSenseMonitor.exe src/main.py
   ```

   This produces `main.dist` containing `GameSenseMonitor.exe` and all dependencies.

## 🤝 Contributing

Contributions are welcome!
Feel free to open issues to report bugs or suggest features, or submit pull requests.
Please follow the project's coding conventions and write clear, well-documented code.
Thank you for helping improve GameSenseMonitor! 🙏
