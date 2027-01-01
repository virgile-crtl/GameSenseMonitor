from gameSense import GameSense
from controller import Controller
from popUp import Popup
from setting import Setting
from data import Data
from deviceLists import DeviceManager
from sonarServer import SonarServer, call_sonar, is_sonar_switching
from updater import run_installer
from utils import *
import multiprocessing, sys

def check_device_switching(popUp, config):
    values = config["app_config_values"]
    while values["device_switching"] and is_sonar_switching():
        choice = popUp.sonar_switching()
        if choice == "quit":
            sys.exit(0)
        if choice == "disable":
            values["device_switching"] = False
            saved_config(popUp, config)

def main_loop(controller, data, gameSense, menu, popUp, infos, config, sonar, devices):
    error_count = 1
    registered = False
    failed_screen = None
    try:
        while menu.is_alive():
            devices.enabled = infos["device_switching"]
            screen = infos["sonar_screen"]
            # A target whose port was taken is only retried once the user picks another one
            if screen != failed_screen:
                try:
                    sonar.apply(screen, infos["sonar_allowed_ips"])
                    failed_screen = None
                except OSError as e:
                    failed_screen = screen
                    popUp.error(f"Sonar screen and Manage devices: port {sonar.port} is already in use.", f"{e}")
            if infos["headset_enabled"]:
                if not registered:
                    connection_with_sonar(controller, gameSense, popUp, menu)
                    registered = True
                try:
                    gameSense.send_event(controller.get_info_to_send(
                    data.get_all_info(infos), infos["current_event"]))
                except Exception as e:
                    error_count = error_count + 1
                    time.sleep(infos["refresh_rate"])
                    if error_count >= infos["display_info_time"] / 2:
                        popUp.error_restart(f"Error while sending data to SteelSeries Engine.\n" +
                        "Verify that SteelSeries Engine is still running.\n" +
                        "Otherwise, restart it and click on 'Restart'.\n" +
                        "If it is running, restart it and click on 'Restart'.", f"{e}", menu)
                        sys.exit(1)
                    continue
                time.sleep(infos["refresh_rate"])
                error_count = reset_counter(controller, error_count, infos)
            else:
                time.sleep(1)
            if config["app_config_values"] != dict(infos):
                config.update({"app_config_values": dict(infos)})
                saved_config(popUp, config)
    except KeyboardInterrupt:
        gameSense.remove_game(controller.get_game())
    finally:
        sonar.stop()


def main():
    try:
        popUp = Popup()
        config = load_config_files()
        data = Data()
        config_values = config["app_config_values"]
        config_values["cpu"] = data.get_device(data.cpus, config_values["cpu"])
        config_values["gpu"] = data.get_device(data.gpus, config_values["gpu"])
        gameSense = GameSense()
        controller = Controller(config)
        devices = DeviceManager(call_sonar)
        sonar = SonarServer(config["app_config_values"]["sonar_ui_port"], devices)
    except Exception as e:
        popUp.error("Error while initializing the program.\n"+
        "Necessary files are missing or cannot be loaded.\n"+
        "Please check the Program Data.", f"{e}")
        sys.exit(1)

    check_device_switching(popUp, config)

    with multiprocessing.Manager() as manager:
        try:
            infos = manager.dict(config["app_config_values"])
            update = manager.dict()
            menu = multiprocessing.Process(target=Setting,
                args=(infos, update, data.get_sensor_names(data.cpus), data.get_sensor_names(data.gpus)))
            menu.daemon = True
            menu.start()
        except Exception as e:
            popUp.error("son process error", f"{e}")
            sys.exit(1)
        if not gameSense.is_running():
            popUp.error_restart("SteelSeries GG is not running.\n" +
            "Start it and click on 'Restart'.", f"No answer from {gameSense.address}", menu)
            sys.exit(1)
        devices.start()
        main_loop(controller, data, gameSense, menu, popUp, infos, config, sonar, devices)
        installer = update.get("installer")
    if installer:
        run_installer(installer)

if __name__ == "__main__":
    main()
