class GameMasterError(Exception):
    """A problem the user can fix; the CLI prints it and exits 2.

    `code` is a stable identifier (for example "missing_keys", "no_xcode_account") that a front end such as the
    GUI maps to its own message and button. The text is for people reading a terminal.
    """

    def __init__(self, message: str, code: str = "error"):
        super().__init__(message)
        self.code = code
