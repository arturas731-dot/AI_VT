
"""Handlers for explicit and natural-language PC control commands."""

try:
    from .pc_control import (
        open_application,
        list_applications,
        open_folder,
        open_file,
        get_system_info,
        get_cpu_info,
        get_ram_info,
        get_disk_info,
        get_drive_info,
        get_battery_info,
        get_gpu_info,
        get_running_processes,
        get_process_details,
        list_open_windows,
        focus_window,
        minimize_window,
        maximize_window,
        restore_window,
        close_window
    )
    from .input_control import (
        move_mouse,
        click_mouse,
        type_text,
        press_key
    )
    from .screen_vision import locate_text_control
    from .pc_intent import might_be_pc_request, detect_pc_intent
    from .scope_policy import (
        is_file_command_blocked,
        is_file_action_blocked
    )
    from .chat_commands import normalize_command_text
except ImportError:
    from pc_control import (
        open_application,
        list_applications,
        open_folder,
        open_file,
        get_system_info,
        get_cpu_info,
        get_ram_info,
        get_disk_info,
        get_drive_info,
        get_battery_info,
        get_gpu_info,
        get_running_processes,
        get_process_details,
        list_open_windows,
        focus_window,
        minimize_window,
        maximize_window,
        restore_window,
        close_window
    )
    from input_control import (
        move_mouse,
        click_mouse,
        type_text,
        press_key
    )
    from screen_vision import locate_text_control
    from pc_intent import might_be_pc_request, detect_pc_intent
    from scope_policy import (
        is_file_command_blocked,
        is_file_action_blocked
    )
    from chat_commands import normalize_command_text


CONFIRMED_ACTIONS = {
    "open_application",
    "open_folder",
    "open_file",
    "close_window",
    "click_mouse",
    "type_text",
    "press_key",
    "click_text_control"
}



def _get_confirmation(
    voice_mode,
    listen_once,
    confirmation_callback=None,
    prompt=None
):
    """Ask the user to confirm a potentially disruptive PC action."""

    if confirmation_callback is not None:
        confirmation = confirmation_callback(
            prompt or "Allow this action?"
        )

    elif voice_mode:
        print("AI: Say yes to allow this action, or no to cancel.")
        confirmation = listen_once()

    else:
        confirmation = input("AI: Allow this action? (yes/no): ")

    return normalize_command_text(confirmation or "")



def _click_text_control(
    target,
    control_text,
    occurrence,
    voice_mode,
    listen_once,
    manual_ack_callback=None
):
    """Recheck an OCR target and click it after the window is focused."""

    focus_result = focus_window(target)

    if (
        not isinstance(focus_result, str)
        or not focus_result.startswith("Successfully focused window:")
    ):
        return (
            "Click cancelled because the target could not be focused: "
            + str(focus_result)
        )

    fresh_result = locate_text_control(
        target,
        control_text,
        occurrence=occurrence
    )

    if not fresh_result.get("found"):
        if fresh_result.get("ambiguous"):
            return "Click cancelled: multiple matching labels found."

        return "Click cancelled: the control could no longer be located."

    fresh_x, fresh_y = fresh_result["screen_center"]

    print(
        f"AI: Fresh OCR coordinates: "
        f"({fresh_x}, {fresh_y})"
    )

    result = click_mouse(
        target,
        fresh_x,
        fresh_y,
        button="left",
        clicks=1
    )

    # Use a physical-click fallback for elevated targets.
    if (
        isinstance(result, str)
        and result.startswith("Error: Click blocked because")
    ):
        print(
            "\nAI: Windows blocked the automatic click "
            "because the target runs with elevated privileges."
        )

        move_result = move_mouse(fresh_x, fresh_y)

        if move_result.startswith("Mouse moved and verified at"):
            print(f"AI: {move_result}")

        elif "Emergency mouse failsafe" in move_result:
            result = move_result
            print(f"AI: {result}")

        else:
            print(
                "AI: Windows did not allow automatic "
                "cursor positioning."
            )
            print(
                f"AI: Please move your mouse manually "
                f"to ({fresh_x}, {fresh_y})."
            )
            print(f"AI: Movement details: {move_result}")

        if "Emergency mouse failsafe" not in move_result:
            print(
                "AI: Physically click the requested control. "
                "Then acknowledge completion below."
            )

            if manual_ack_callback is not None:
                manual_ack = manual_ack_callback(
                    f"Windows blocked automatic clicking.\n\n"
                    f"Target window: {target}\n"
                    f"Control: {control_text}\n"
                    f"Coordinates: ({fresh_x}, {fresh_y})\n\n"
                    "Physically click the requested control, "
                    "then confirm completion."
                )

            elif voice_mode:
                print(
                    "AI: Say 'done' after clicking, "
                    "or say 'cancel'."
                )
                manual_ack = listen_once() or ""

            else:
                manual_ack = input(
                    f"AI: Move to ({fresh_x}, {fresh_y}) if needed, "
                    "physically click the control, then press "
                    "Enter (or type cancel): "
                )

            manual_ack = normalize_command_text(manual_ack)

            if voice_mode:
                if manual_ack in {"done", "yes", "continue"}:
                    result = (
                        "Manual click acknowledged. "
                        "Application state has not been independently verified."
                    )
                else:
                    result = (
                        "Manual click was not confirmed. "
                        "Application state remains unverified."
                    )
            else:
                if manual_ack in {"cancel", "no", "stop"}:
                    result = "Manual click cancelled by user."
                else:
                    result = (
                        "Manual click acknowledged. "
                        "Application state has not been independently verified."
                    )

    return result


def handle_pc_command(
    user_input,
    *,
    active_conversation_scope,
    voice_mode,
    listen_once,
    model,
    confirmation_callback=None,
    manual_ack_callback=None
):
    """Handle PC commands and return whether the input was consumed."""

    # Enforce scope restrictions for manual file and folder commands.
    if is_file_command_blocked(
        user_input,
        active_conversation_scope
    ):
        print(
            "AI: File access is unavailable in the "
            f"{active_conversation_scope} scope.\n"
        )
        return True

    # LIST APPROVED APPLICATIONS
    if user_input == "/apps":
        applications = list_applications()

        if applications:
            print("AI: Available applications:")
            for application in applications:
                print(f"- {application}")
        else:
            print("AI: No approved applications are available.")

        print()
        return True

    # OPEN AN APPROVED APPLICATION
    if user_input == "/open" or user_input.startswith("/open "):
        parts = user_input.split(maxsplit=1)

        if len(parts) < 2 or not parts[1].strip():
            print("AI: Specify an application. Example: /open notepad\n")
            return True

        result = open_application(parts[1].strip())
        print(f"AI: {result}\n")
        return True

    # OPEN AN APPROVED FOLDER
    if user_input.startswith("/openfolder"):
        parts = user_input.split(maxsplit=1)

        if len(parts) < 2 or not parts[1].strip():
            print("AI: Specify a folder. Example: /openfolder data\n")
            return True

        result = open_folder(parts[1].strip())
        print(f"AI: {result}\n")
        return True

    # OPEN AN APPROVED FILE
    if user_input.startswith("/openfile"):
        parts = user_input.split(maxsplit=1)

        if len(parts) < 2 or not parts[1].strip():
            print("AI: Specify a file. Example: /openfile data/test.txt\n")
            return True

        result = open_file(parts[1].strip())
        print(f"AI: {result}\n")
        return True

    # DIRECT SYSTEM INFORMATION COMMANDS
    direct_commands = {
        "/system": get_system_info,
        "/cpu": get_cpu_info,
        "/ram": get_ram_info,
        "/disk": get_disk_info,
        "/battery": get_battery_info,
        "/gpu": get_gpu_info,
        "/processes": get_running_processes
    }

    if user_input in direct_commands:
        print(f"\nAI: {direct_commands[user_input]()}\n")
        return True

    if user_input == "/topcpu":
        print(f"\nAI: {get_running_processes(sort_by='cpu')}\n")
        return True

    # NATURAL-LANGUAGE PC CONTROL
    intent = {
        "action": "none",
        "target": ""
    }

    if might_be_pc_request(user_input):
        intent = detect_pc_intent(user_input, model)

    action = intent["action"]
    target = intent["target"]

    x = intent.get("x")
    y = intent.get("y")
    button = intent.get("button", "left")
    clicks = intent.get("clicks", 1)
    text_to_type = intent.get("text", "")
    key = intent.get("key", "")
    control_text = intent.get("control_text", "")
    occurrence = intent.get("occurrence")

    # No PC action was identified; allow normal conversation.
    if action == "none":
        return False

    # MOUSE MOVEMENT
    if action == "move_mouse":
        print(f"\nAI: {move_mouse(x, y)}\n")
        return True

    # SYSTEM AND PROCESS INFORMATION
    information_actions = {
        "system": get_system_info,
        "cpu": get_cpu_info,
        "gpu": get_gpu_info,
        "ram": get_ram_info,
        "disk": get_disk_info,
        "battery": get_battery_info,
        "processes": get_running_processes,
        "windows": list_open_windows
    }

    if action in information_actions:
        print(f"\nAI: {information_actions[action]()}\n")
        return True

    if action == "drive":
        if len(target) != 1 or not target.isalpha():
            print("AI: Invalid drive letter.\n")
            return True

        print(f"\nAI: {get_drive_info(target)}\n")
        return True

    if action == "process_detail":
        print(f"\nAI: {get_process_details(target)}\n")
        return True

    # WINDOW MANAGEMENT
    window_actions = {
        "focus_window": focus_window,
        "minimize_window": minimize_window,
        "maximize_window": maximize_window,
        "restore_window": restore_window
    }

    if action in window_actions:
        print(f"\nAI: {window_actions[action](target)}\n")
        return True

    # Unsupported or non-action intent; preserve normal conversation.
    if action not in CONFIRMED_ACTIONS:
        return False

    if not target:
        print("AI: I couldn't identify what you want to open.\n")
        return True

    # Reject restricted file operations before asking for confirmation.
    if is_file_action_blocked(action, active_conversation_scope):
        print(
            "AI: File and folder access is unavailable "
            f"in the {active_conversation_scope} scope.\n"
        )
        return True

    print(f"\nAI wants to perform: {action}")

    # OCR-BASED VISUAL CONTROL PREVIEW
    if action == "click_text_control":
        print(f"Target window: {target}")
        print(f"Visible text to locate: {control_text}")

        control_result = locate_text_control(
            target,
            control_text,
            occurrence=occurrence
        )

        if not control_result.get("found"):
            if control_result.get("ambiguous"):
                print(
                    "AI: Multiple matching labels were found. "
                    "Please specify first, second, or another occurrence."
                )
            else:
                print("AI: Could not locate that text in the target window.")

            return True

        x, y = control_result["screen_center"]

        print(f"OCR confidence: {control_result['confidence']:.2%}")
        print(f"Detected coordinates: ({x}, {y})")

    if action == "click_mouse":
        print(f"Target window: {target}")
        print(f"Coordinates: ({x}, {y})")
        print(f"Mouse button: {button}")
        print(f"Number of clicks: {clicks}")

    elif action == "type_text":
        print(f"Target window: {target}")
        print(f"Exact text to type: {text_to_type}")

    elif action == "press_key":
        print(f"Target window: {target}")
        print(f"Key to press: {key}")

    else:
        print(f"Target: {target}")

    confirmation_details = [
        "The assistant wants to perform a PC action.",
        f"Action: {action}",
        f"Target: {target}"
    ]

    if action == "click_mouse":
        confirmation_details.extend([
            f"Coordinates: ({x}, {y})",
            f"Mouse button: {button}",
            f"Number of clicks: {clicks}"
        ])

    elif action == "type_text":
        confirmation_details.append(
            f"Exact text to type: {text_to_type}"
        )

    elif action == "press_key":
        confirmation_details.append(
            f"Key to press: {key}"
        )

    elif action == "click_text_control":
        confirmation_details.extend([
            f"Visible text: {control_text}",
            f"Coordinates: ({x}, {y})"
        ])

    confirmation_prompt = "\n".join(confirmation_details)

    confirmation = _get_confirmation(
        voice_mode,
        listen_once,
        confirmation_callback=confirmation_callback,
        prompt=confirmation_prompt
    )

    if confirmation != "yes":
        print("AI: Action cancelled.\n")
        return True

    # Recheck scope immediately before performing the action.
    if is_file_action_blocked(action, active_conversation_scope):
        result = (
            "File and folder access is unavailable "
            f"in the {active_conversation_scope} scope."
        )

    elif action == "open_application":
        result = open_application(target)

    elif action == "open_folder":
        result = open_folder(target)

    elif action == "open_file":
        result = open_file(target)

    elif action == "close_window":
        result = close_window(target)

    elif action == "click_mouse":
        result = click_mouse(
            target,
            x,
            y,
            button=button,
            clicks=clicks
        )

    elif action == "click_text_control":
        result = _click_text_control(
            target,
            control_text,
            occurrence,
            voice_mode,
            listen_once,
            manual_ack_callback=manual_ack_callback
        )

    elif action == "type_text":
        result = type_text(target, text_to_type)

    elif action == "press_key":
        result = press_key(target, key)

    else:
        return False

    print(f"AI: {result}\n")
    return True
