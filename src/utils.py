import json, os, sys, time

# Kept out of the installer so that updates don't reset the user's settings
USER_CONFIG = "assets\\config\\userConfig.json"
# Values saved by versions up to 2.2.4
OLD_SONAR_SCREENS = {"xeneon": "local", "phonebox": "network"}

def get_resource_path(relative_path):
    base_path = os.path.dirname(os.path.abspath(__file__))
    if "__compiled__" not in globals():
        # Not compiled by Nuitka: assets are at repo root, one level above src/
        base_path = os.path.dirname(base_path)
    return os.path.join(base_path, relative_path)

def saved_config(popUp, config):
    try:
        with open(get_resource_path(USER_CONFIG), 'w') as config_file:
            json.dump({"app_config_values": config["app_config_values"]}, config_file, indent=4)
    except Exception as e:
        print(f"Error while saving the config file.\n{e}")
        popUp.error("Error while saving the config file.\n"+
        "If data has been modified, it may not have been saved.", f"{e}")
        sys.exit(1)

def connection_with_sonar(controller, gameSense, popUp, menu):
    try:
        gameSense.register_game(controller.get_game_info())
        for event in controller.get_event_to_register():
            gameSense.register_event(event)
        for event in controller.get_event_to_bind():
            gameSense.bind_event(event)
    except Exception as e:
        popUp.error_restart("Error during connection with SteelSeries Engine.\nSteelSeries Engine must be running.\n" +
        "Verify if it is running in the background.\nOtherwise, start it and click on 'Restart'.", f"{e}", menu)
        sys.exit(1)

def load_config_files():
        config_file =open(get_resource_path("assets\\config\\appConfig.json"), 'r+')
        infos = (json.load(config_file))
        config_file.close()
        user_config_path = get_resource_path(USER_CONFIG)
        if os.path.exists(user_config_path):
            with open(user_config_path) as user_config:
                infos["app_config_values"].update(json.load(user_config)["app_config_values"])
        event_to_bind = infos.get("event_to_bind", [])
        event_to_register = infos.get("event_to_register", [])
        if not event_to_bind or event_to_bind == []:
            raise Exception("The configuration file seems corrupted.\n"+
            "Error while getting the events to bind.\n")
        if not event_to_register or event_to_register == []:
            raise Exception("The configuration file seems corrupted.\n"+
            "Error while getting the events to register.\n")
        if not infos["app_config_values"]["refresh_rate"]:
            raise Exception("The configuration file seems corrupted.\n"+
            "Error while getting the refresh rate.\n")
        if not "display_volume_time" in infos["app_config_values"]:
            raise Exception("The configuration file seems corrupted.\n"+
            "Error while getting the display volume time.\n")
        if not "display_info_time" in infos["app_config_values"]:
            raise Exception("The configuration file seems corrupted.\n"+
            "Error while getting the display info time.\n")
        if not "current_event" in infos["app_config_values"]:
            raise Exception("The configuration file seems corrupted.\n"+
            "Error while getting the current event.\n")
        if not "task_activation" in infos["app_config_values"]:
            raise Exception("The configuration file seems corrupted.\n"+
            "Error while getting the task activation.\n")
        if not "headset_enabled" in infos["app_config_values"]:
            raise Exception("The configuration file seems corrupted.\n"+
            "Error while getting the headset screen activation.\n")
        if not "device_switching" in infos["app_config_values"]:
            raise Exception("The configuration file seems corrupted.\n"+
            "Error while getting the device switching activation.\n")
        sonar_screen = infos["app_config_values"].get("sonar_screen")
        sonar_screen = OLD_SONAR_SCREENS.get(sonar_screen, sonar_screen)
        if sonar_screen not in ("off", "local", "network"):
            raise Exception("The configuration file seems corrupted.\n"+
            "Error while getting the sonar screen.\n")
        infos["app_config_values"]["sonar_screen"] = sonar_screen
        port = infos["app_config_values"].get("sonar_ui_port")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise Exception("The configuration file seems corrupted.\n"+
            "The sonar UI port must be a number between 1 and 65535.\n")
        i = 0
        for event in event_to_register:
            if event.get("event", "") == infos["app_config_values"]["current_event"]:
                i += 1
        if i == 0:
            raise Exception("The configuration file seems corrupted.\n"+
            "The current event is not in the list of events.\n")
        return infos

def reset_counter(controller, error_count, infos):
    # timer counts sends, not seconds
    if controller.get_timer() * infos["refresh_rate"] >= infos["display_info_time"]:
        controller.set_timer(0)
        time.sleep(infos["display_volume_time"])
        return 0
    return error_count