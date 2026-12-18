"""Credentials for the explicit, fixed-endpoint NVIDIA evaluations only."""
import getpass
import os
import warnings

NAME = 'NVIDIA_API_KEY'


def _checked(value):
    value = value.strip()
    if not value or not value.isascii() or not value.isprintable() or ' ' in value:
        raise ValueError('Invalid NVIDIA key. Check the value locally.')
    return value


def user_value():
    """An existing Windows desktop may still have an older process environment."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_QUERY_VALUE) as key:
            value, kind = winreg.QueryValueEx(key, NAME)
            return value.strip() if kind in (winreg.REG_SZ,winreg.REG_EXPAND_SZ) else ''
    except (ImportError, OSError):
        return ''


def configured():
    return os.environ.get(NAME, '').strip() or user_value()


def obtain():
    """Use a hidden terminal prompt only when no environment key is configured."""
    value = configured()
    if not value:
        if not os.isatty(0):
            raise RuntimeError('Set NVIDIA_API_KEY or run from an interactive terminal.')
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            value = getpass.getpass('NVIDIA free API key (hidden, not saved): ')
    return _checked(value)


def save_for_user(value):
    """Called only when the local user explicitly chooses Windows persistence."""
    import winreg
    value = _checked(value)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, value)
