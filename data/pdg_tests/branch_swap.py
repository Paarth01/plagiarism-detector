def check_access(is_admin):
    if not is_admin:
        message = "denied"
        log_level = "warning"
    else:
        message = "granted"
        log_level = "info"
    return message, log_level
