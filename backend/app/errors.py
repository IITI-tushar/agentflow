# Raise this when retrying can never help (bad URL, 404, blocked host...).
class NoRetry(Exception):
    pass
