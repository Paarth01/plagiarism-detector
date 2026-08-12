def check_access(is_admin):
    if is_admin:
        message = "granted"
        log_level = "info"
    else:
        message = "denied"
        log_level = "warning"
    return message, log_level
