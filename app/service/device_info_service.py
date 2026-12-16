from user_agents import parse


def get_device_info(user_agent_string: str | None):
    if not user_agent_string:
        return {
            "browser": "Unknown",
            "browser_version": "Unknown",
            "os": "Unknown",
            "device": "Unknown",
        }

    user_agent = parse(user_agent_string)

    return {
        "browser": user_agent.browser.family,
        "browser_version": user_agent.browser.version_string,
        "os": user_agent.os.family,
        "device": user_agent.device.family,
    }
